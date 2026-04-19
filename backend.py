from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import psutil
from flask import Flask, jsonify, request, send_file, send_from_directory
try:
    from waitress import serve
except ImportError:
    serve = None
from intent_detector import IntentDetector
from logger import NeuroLogger
from ml_feedback import predict_optimal_aggression, update_model_from_history
from ml_behavior import update_behavior_model_from_history
from ml_intent import update_intent_model_from_history
from monitor import SystemMonitor
from permission_manager import ConsentRequiredError, PermissionManager, RISK_SUMMARY
from scheduler import ResourceScheduler
from dashboard_state import build_performance_comparison

try:
    import win32gui  # type: ignore
except ImportError:
    win32gui = None


app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "Frontend"
UI_FILE = FRONTEND_DIR / "neurosched_live_tab_detection.html"

if not UI_FILE.exists():
    UI_FILE = BASE_DIR / "neurosched_live_tab_detection.html"

FEEDBACK_HISTORY_PATH = BASE_DIR / "feedback_history.json"

SYSTEM_PROCESS_NAMES = {
    "system",
    "system idle process",
    "idle",
    "registry",
    "services.exe",
    "svchost.exe",
    "csrss.exe",
    "wininit.exe",
    "winlogon.exe",
    "smss.exe",
    "launchd",
    "kernel_task",
    "audio",
    "vtencoder",
    "sandbox",
    "neurosched",
}
PROTECTED_SUBSTRINGS = (
    "python",
    "flask",
    "terminal",
    "iterm",
    "taskmgr",
    "activity monitor",
    "audio",
    "vtencoder",
    "sandbox",
)
MAX_LOW_PRIORITY_CHANGES = 6
MAX_APPS_RETURNED = 50

APP_RULES = [
    {
        "match": ("chrome", "msedge", "firefox", "safari", "brave"),
        "app": "Browser",
        "intent": "Browsing",
        "feature": "Focus boost",
    },
    {
        "match": ("code", "code helper", "pycharm", "idea", "cursor", "sublime_text"),
        "app": "IDE",
        "intent": "Coding",
        "feature": "Developer mode",
    },
    {
        "match": ("zoom", "teams", "slack", "discord", "webex", "skype"),
        "app": "Communication",
        "intent": "Meeting",
        "feature": "Call protection",
    },
    {
        "match": ("spotify", "music", "vlc", "iina"),
        "app": "Media",
        "intent": "Media",
        "feature": "Playback balance",
    },
    {
        "match": ("valorant", "steam", "epicgameslauncher", "riot client", "riotclientservices"),
        "app": "Gaming",
        "intent": "Gaming",
        "feature": "Zero-lag mode",
    },
    {
        "match": ("notion", "figma", "obsidian", "word", "excel", "powerpoint"),
        "app": "Productivity",
        "intent": "Productivity",
        "feature": "Balanced mode",
    },
]

DEFAULT_WORKLOAD_PROFILE = {
    "priority_apps": [],
    "focus_target_app": "",
    "notes": "",
}


def build_capabilities(is_privileged: bool) -> dict[str, Any]:
    system = platform.system()
    return {
        "advanced_prototype": True,
        "platform": system,
        "live_priority": True,
        "focus_mode": True,
        "priority_boost_requires_admin": system in {"Darwin", "Linux"} and not is_privileged,
        "zero_lag_suspend": system in {"Darwin", "Linux"},
        "memory_limits": (system == "Linux" and is_privileged)
        or (system == "Darwin" and is_privileged),
        "cpu_isolation": (system == "Linux" and is_privileged) or system == "Darwin",
        "darwin_taskpolicy": system == "Darwin",
        "windows_affinity": system == "Windows",
        "secure_escalation_flow": True,
        "stability_guardrails": True,
        "tab_control": False,
        "notes": {
            "focus": "Auto Focus Mode boosts the foreground app, throttles common distractions, and uses Linux cgroup CPU/RAM caps when available.",
            "priority": "Process priority changes are real (nice / SetPriorityClass). Raising priority usually needs root/Admin; lowering often works for owned processes.",
            "zero_lag": "Zero-lag can suspend selected background processes on macOS/Linux for processes this app is allowed to control.",
            "memory": "Linux: cgroup memory.max. macOS (root): optional soft cap via taskpolicy -m when the OS accepts it for live PIDs.",
            "cpu": "Linux: cgroup CPU quota. macOS: renice + taskpolicy (-b / QoS). Windows: priority class + optional single-core affinity for background lanes.",
            "tabs": "Browser tabs are inferred from the active app/window, not controlled individually.",
        },
    }


def safe_process_iter(attrs):
    try:
        iterator = psutil.process_iter(attrs)
    except (psutil.Error, PermissionError, OSError):
        return []

    while True:
        try:
            yield next(iterator)
        except StopIteration:
            return
        except (psutil.Error, PermissionError, OSError):
            return


def check_privileges() -> bool:
    if os.name == "nt":
        try:
            import ctypes

            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            return False
    try:
        return os.geteuid() == 0
    except AttributeError:
        return False


def get_active_window() -> str:
    system = platform.system()

    if system == "Windows" and win32gui is not None:
        window = win32gui.GetForegroundWindow()
        return win32gui.GetWindowText(window).strip() or "Unknown"

    if system == "Darwin":
        script = (
            'tell application "System Events" to get name of first application '
            "process whose frontmost is true"
        )
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip() or "Unknown"
        except Exception:
            return "Unknown"

    if system == "Linux":
        try:
            result = subprocess.run(
                ["xdotool", "getactivewindow", "getwindowname"],
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip() or "Unknown"
        except Exception:
            return "Unknown"

    return "Unknown"


def normalize_name(raw_name: str | None) -> str:
    return (raw_name or "").strip().lower()


def tokenize_active_window(title: str) -> set[str]:
    tokens = set()
    cleaned = title.lower().replace("|", " ").replace("-", " ").replace("—", " ")
    for piece in cleaned.split():
        piece = piece.strip("()[]{}.,:;'\"")
        if len(piece) >= 3:
            tokens.add(piece)
    return tokens


def is_protected_process(name: str) -> bool:
    if name in SYSTEM_PROCESS_NAMES:
        return True
    return any(part in name for part in PROTECTED_SUBSTRINGS)


def set_priority(proc: psutil.Process, level: str) -> dict[str, Any]:
    current = None
    try:
        current = proc.nice()
        system = platform.system()

        if system == "Windows":
            if level == "high":
                target = psutil.HIGH_PRIORITY_CLASS
            elif level == "low":
                target = psutil.IDLE_PRIORITY_CLASS
            else:
                target = psutil.NORMAL_PRIORITY_CLASS
        else:
            if level == "high":
                target = -5
            elif level == "low":
                target = 10
            else:
                target = 0

        if current == target:
            return {"ok": False, "reason": "unchanged", "from": str(current), "to": str(target)}

        proc.nice(target)
        return {"ok": True, "from": str(current), "to": str(target)}
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return {"ok": False, "reason": "gone"}
    except psutil.AccessDenied:
        return {"ok": False, "reason": "access_denied", "from": str(current)}
    except Exception as exc:
        return {"ok": False, "reason": type(exc).__name__, "from": str(current)}


def choose_targets(active_window: str) -> tuple[set[int], set[str]]:
    active_tokens = tokenize_active_window(active_window)
    active_pids: set[int] = set()
    active_names: set[str] = set()

    for proc in safe_process_iter(["pid", "name"]):
        name = normalize_name(proc.info.get("name"))
        if not name or is_protected_process(name):
            continue

        stem = name.replace(".exe", "")
        if any(
            stem == token
            or stem.startswith(token + " ")
            or stem.startswith(token + "(")
            or stem.startswith(token + "-")
            for token in active_tokens
        ):
            active_pids.add(proc.info["pid"])
            active_names.add(name)

    return active_pids, active_names


def classify_app(name: str) -> dict[str, str]:
    for rule in APP_RULES:
        if any(name == token or name.startswith(token + " ") or name.startswith(token + "(") for token in rule["match"]):
            return {
                "app_group": rule["app"],
                "intent": rule["intent"],
                "feature": rule["feature"],
            }
    return {
        "app_group": name.replace(".exe", "").title(),
        "intent": "General",
        "feature": "Observe only",
    }


def group_processes(processes: dict[int, dict[str, Any]], active_window: str) -> dict[str, Any]:
    active_pids, active_names = choose_targets(active_window)
    apps: list[dict[str, Any]] = []
    grouped_apps: dict[str, dict[str, Any]] = {}

    for pid, proc in processes.items():
        name = normalize_name(proc.get("name"))
        if not name or is_protected_process(name):
            continue

        memory_mb = round(float(proc.get("ram_mb", 0.0)), 1)
        cpu_percent = round(float(proc.get("cpu", 0.0)), 1)
        is_active = pid in active_pids
        classification = classify_app(name)
        apps.append(
            {
                "pid": pid,
                "name": name,
                "memory_mb": memory_mb,
                "cpu_percent": cpu_percent,
                "status": "Active" if is_active else "Running",
                "priority": "High" if is_active else "Normal",
                "focus": is_active,
                "intent": classification["intent"],
                "feature": classification["feature"],
                "app_group": classification["app_group"],
            }
        )

        group_key = classification["app_group"]
        grouped = grouped_apps.get(group_key)
        if grouped is None:
            grouped_apps[group_key] = {
                "name": group_key,
                "intent": classification["intent"],
                "feature": classification["feature"],
                "memory_mb": memory_mb,
                "cpu_percent": cpu_percent,
                "process_count": 1,
                "status": "Active" if is_active else "Running",
                "priority": "High" if is_active else "Normal",
                "focus": is_active,
            }
        else:
            grouped["memory_mb"] = round(grouped["memory_mb"] + memory_mb, 1)
            grouped["cpu_percent"] = round(grouped["cpu_percent"] + cpu_percent, 1)
            grouped["process_count"] += 1
            grouped["focus"] = grouped["focus"] or is_active
            if is_active:
                grouped["status"] = "Active"
                grouped["priority"] = "High"

    apps.sort(key=lambda item: (0 if item["focus"] else 1, -item["memory_mb"], item["name"]))
    grouped_list = sorted(
        grouped_apps.values(),
        key=lambda item: (0 if item["focus"] else 1, -item["memory_mb"], item["name"]),
    )
    return {
        "active_app": active_window,
        "matched_processes": sorted(active_names),
        "platform": platform.system(),
        "count": len(apps),
        "apps": apps[:MAX_APPS_RETURNED],
        "all_apps": apps,
        "grouped_apps": grouped_list,
        "grouped_count": len(grouped_list),
    }


def list_running_apps() -> dict[str, Any]:
    snapshot = {"all_procs": {}, "active_window": get_active_window()}
    for proc in safe_process_iter(["pid", "name", "memory_info", "cpu_percent", "nice"]):
        try:
            info = proc.info
            memory_info = info.get("memory_info")
            snapshot["all_procs"][info["pid"]] = {
                "name": normalize_name(info.get("name")),
                "cpu": round(proc.cpu_percent(interval=None), 2),
                "ram_mb": round(memory_info.rss / (1024 * 1024), 1) if memory_info else 0.0,
                "nice": info.get("nice", 0),
            }
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return group_processes(snapshot["all_procs"], snapshot["active_window"])


class NeuroSchedService:
    def __init__(self) -> None:
        self.platform = platform.system()
        self.is_privileged = check_privileges()
        # Live OS control when not in simulation env. Consent is required unless NEUROSCHED_SKIP_CONSENT=1.
        raw_dry = os.environ.get("NEUROSCHED_DRY_RUN", "").strip().lower()
        self.live_apply_enabled = raw_dry not in {"1", "true", "yes", "on"}
        self.logger = NeuroLogger(str(BASE_DIR / "neurosched.log"))
        self.permission_manager = PermissionManager(BASE_DIR)
        if not self.permission_manager.has_valid_consent():
            self.live_apply_enabled = False
        self.monitor = SystemMonitor()
        self.detector = IntentDetector()
        self.scheduler = ResourceScheduler(dry_run=not self.live_apply_enabled, logger=self.logger)
        self.lock = threading.Lock()
        self.cycle = 0
        self.last_result: dict[str, Any] | None = None
        self.workload_profile: dict[str, Any] = dict(DEFAULT_WORKLOAD_PROFILE)
        self.control_overrides: dict[str, bool | None] = {
            "zero_lag_enabled": None,
            "focus_mode_enabled": None,
        }
        self.capabilities = build_capabilities(self.is_privileged)
        self.feedback_history: list[dict[str, Any]] = self._load_feedback_history()
        self.last_stability_event: dict[str, Any] | None = None
        self._model_update_thread: threading.Thread | None = None
        self._model_update_pending = False
        self._model_update_lock = threading.Lock()
        self._schedule_model_update_from_history()

    def set_dry_run(self, dry_run: bool) -> None:
        """Backward-compatible: dry_run=True disables live OS changes."""
        if not dry_run and not self.permission_manager.has_valid_consent():
            raise ConsentRequiredError("optimization consent not granted")
        self.live_apply_enabled = not dry_run
        self.scheduler.dry_run = dry_run

    def _load_feedback_history(self) -> list[dict[str, Any]]:
        try:
            with FEEDBACK_HISTORY_PATH.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, list):
                return [item for item in payload if isinstance(item, dict)][-50:]
        except Exception:
            pass
        return []

    def _save_feedback_history(self) -> None:
        try:
            with FEEDBACK_HISTORY_PATH.open("w", encoding="utf-8") as handle:
                json.dump(self.feedback_history[-50:], handle, indent=2)
        except Exception as exc:
            if self.logger:
                self.logger.log(f"Failed to save feedback history: {exc}")

    def _schedule_model_update_from_history(self) -> None:
        with self._model_update_lock:
            if self._model_update_thread and self._model_update_thread.is_alive():
                self._model_update_pending = True
                return

            history_snapshot = list(self.feedback_history)
            self._model_update_pending = False
            self._model_update_thread = threading.Thread(
                target=self._run_model_update_from_history,
                args=(history_snapshot,),
                daemon=True,
            )
            self._model_update_thread.start()

    def _run_model_update_from_history(self, history_snapshot: list[dict[str, Any]]) -> None:
        pending_snapshot = history_snapshot

        while True:
            try:
                feedback_result = update_model_from_history(pending_snapshot)
                intent_result = update_intent_model_from_history(pending_snapshot)
                behavior_result = update_behavior_model_from_history(pending_snapshot)
                if self.logger and feedback_result.get("updated"):
                    self.logger.log(
                        "Updated ML feedback model from history "
                        f"({feedback_result.get('history_rows', 0)} history rows)"
                    )
                if self.logger and intent_result.get("updated"):
                    self.logger.log(
                        "Updated ML intent model from history "
                        f"({intent_result.get('history_rows', 0)} history rows)"
                    )
                if self.logger and behavior_result.get("updated"):
                    self.logger.log(
                        "Updated behavior / time-pattern model from history "
                        f"({behavior_result.get('history_rows', 0)} history rows)"
                    )
            except Exception as exc:
                if self.logger:
                    self.logger.log(f"Failed to update ML models from feedback history: {exc}")

            with self._model_update_lock:
                if not self._model_update_pending:
                    self._model_update_thread = None
                    return
                self._model_update_pending = False
                pending_snapshot = list(self.feedback_history)

    def get_control_state(self) -> dict[str, Any]:
        perm = self.permission_manager.status_payload(self.is_privileged)
        return {
            "zero_lag_enabled": self.scheduler.zero_lag_enabled,
            "focus_mode_enabled": self.scheduler.focus_mode_enabled,
            "zero_lag_source": "manual" if self.control_overrides["zero_lag_enabled"] is not None else "auto",
            "focus_mode_source": "manual" if self.control_overrides["focus_mode_enabled"] is not None else "auto",
            "is_privileged": self.is_privileged,
            "live_apply": self.live_apply_enabled,
            "dry_run": not self.live_apply_enabled,
            "optimization_consent": perm["optimization_consent"],
            "consent_required": perm["consent_required"],
            "consent_stale": perm["record_stale"],
            "skip_consent_env_active": perm["skip_consent_env_active"],
            "capabilities": self.capabilities,
        }

    def update_controls(self, payload: dict[str, Any] | None) -> dict[str, Any]:
        payload = payload or {}
        zero_lag_enabled = self.scheduler.zero_lag_enabled
        focus_mode_enabled = self.scheduler.focus_mode_enabled

        if "zero_lag_enabled" in payload:
            zero_lag_enabled = bool(payload.get("zero_lag_enabled"))
            self.control_overrides["zero_lag_enabled"] = zero_lag_enabled
        if "focus_mode_enabled" in payload:
            focus_mode_enabled = bool(payload.get("focus_mode_enabled"))
            self.control_overrides["focus_mode_enabled"] = focus_mode_enabled
        if "live_apply" in payload:
            want_live = bool(payload.get("live_apply"))
            if want_live and not self.permission_manager.has_valid_consent():
                raise ConsentRequiredError("live_apply requires optimization consent")
            self.live_apply_enabled = want_live
            self.scheduler.dry_run = not self.live_apply_enabled
        elif "dry_run" in payload:
            want_dry = bool(payload.get("dry_run"))
            if not want_dry and not self.permission_manager.has_valid_consent():
                raise ConsentRequiredError("disabling dry_run requires optimization consent")
            self.live_apply_enabled = not want_dry
            self.scheduler.dry_run = want_dry

        with self.lock:
            self.scheduler.zero_lag_enabled = zero_lag_enabled
            self.scheduler.focus_mode_enabled = focus_mode_enabled
            if not zero_lag_enabled:
                self.scheduler._resume_zero_lag_processes(reason="zero-lag disabled from UI")

            if self.last_result is not None:
                self.last_result["controls"] = self.get_control_state()

        return self.get_control_state()

    def get_workload_profile(self) -> dict[str, Any]:
        profile = dict(self.workload_profile)
        profile["effective_intent"] = self.scheduler.resolve_effective_intent("Browsing", profile)
        profile["enabled"] = bool(profile.get("priority_apps"))
        profile["focus_target_app"] = str(profile.get("focus_target_app", "")).strip()
        profile["focus_target_required"] = self.scheduler.focus_mode_enabled and not profile["focus_target_app"]
        return profile

    def set_workload_profile(self, payload: dict[str, Any] | None) -> dict[str, Any]:
        payload = payload or {}
        raw_apps = payload.get("priority_apps", [])
        focus_target_app = str(payload.get("focus_target_app", "")).strip()
        notes = str(payload.get("notes", "")).strip()

        if isinstance(raw_apps, str):
            pieces = re.split(r"[\n,]+", raw_apps)
        elif isinstance(raw_apps, list):
            pieces = raw_apps
        else:
            pieces = []

        cleaned_apps = []
        for item in pieces:
            normalized = str(item).strip()
            if normalized and normalized.lower() not in {entry.lower() for entry in cleaned_apps}:
                cleaned_apps.append(normalized)

        with self.lock:
            self.workload_profile = {
                "priority_apps": cleaned_apps[:5],
                "focus_target_app": focus_target_app[:80],
                "notes": notes[:240],
            }
            if self.last_result is not None:
                self.last_result["workload_profile"] = self.get_workload_profile()

        return self.get_workload_profile()

    def _apply_control_preferences(self) -> None:
        zero_lag_override = self.control_overrides.get("zero_lag_enabled")
        focus_mode_override = self.control_overrides.get("focus_mode_enabled")

        if focus_mode_override is not None:
            self.scheduler.focus_mode_enabled = bool(focus_mode_override)
        if zero_lag_override is not None:
            self.scheduler.zero_lag_enabled = bool(zero_lag_override)
            if not zero_lag_override:
                self.scheduler._resume_zero_lag_processes(reason="manual zero-lag override disabled")

    def observe(self) -> dict[str, Any]:
        with self.lock:
            snapshot = self.monitor.snapshot()
            grouped = group_processes(snapshot["all_procs"], snapshot["active_window"])
            detected_intent, confidence, scores = self.detector.detect(snapshot)
            self.scheduler.apply_intelligence(self.detector.last_analysis)
            self._apply_control_preferences()
            effective_intent = self.scheduler.resolve_effective_intent(
                detected_intent,
                self.workload_profile,
            )
            return self._build_payload(
                snapshot=snapshot,
                grouped=grouped,
                intent=effective_intent,
                detected_intent=detected_intent,
                confidence=confidence,
                scores=scores,
                actions=[],
                mode="observe",
                include_all_apps=True,
            )

    def run_cycle(self, apply_changes: bool = True) -> dict[str, Any]:
        with self.lock:
            self.cycle += 1
            performance_before = self.scheduler.measure_performance()
            snapshot_before = self.monitor.snapshot()
            grouped_before = group_processes(snapshot_before["all_procs"], snapshot_before["active_window"])
            detected_intent, confidence, scores = self.detector.detect(snapshot_before)
            self.scheduler.apply_intelligence(self.detector.last_analysis)
            self._apply_control_preferences()
            effective_intent = self.scheduler.resolve_effective_intent(
                detected_intent,
                self.workload_profile,
            )

            effective_apply = (
                apply_changes
                and self.live_apply_enabled
                and self.permission_manager.has_valid_consent()
            )
            original_dry_run = self.scheduler.dry_run
            self.scheduler.dry_run = not effective_apply
            try:
                actions = self.scheduler.apply(
                    snapshot_before,
                    effective_intent,
                    confidence,
                    workload_profile=self.workload_profile,
                    history=self.feedback_history,
                )
            finally:
                self.scheduler.dry_run = original_dry_run

            snapshot_after = snapshot_before
            grouped_after = grouped_before
            performance_after = performance_before
            if effective_apply and actions:
                time.sleep(2)
                performance_after = self.scheduler.measure_performance()
                snapshot_after = self.monitor.snapshot()
                grouped_after = group_processes(snapshot_after["all_procs"], snapshot_after["active_window"])
            elif not effective_apply:
                performance_after = self.scheduler.measure_performance(interval=0.05)

            feedback = self._build_feedback(
                before_snapshot=snapshot_before,
                after_snapshot=snapshot_after,
                before_grouped=grouped_before,
                after_grouped=grouped_after,
                actions=actions,
                mode="apply" if effective_apply else "dry_run",
                performance_before=performance_before,
                performance_after=performance_after,
                predicted_intent=detected_intent,
                effective_intent=effective_intent,
                confidence=confidence,
            )
            updated_aggression = self._update_adaptive_aggression(
                feedback,
                effective_intent,
                confidence,
            )
            feedback["adaptive_aggression"] = updated_aggression
            self.scheduler.adjust_behavior_from_feedback(feedback)
            self.feedback_history = (self.feedback_history + [feedback])[-50:]
            self._save_feedback_history()
            self._schedule_model_update_from_history()

            payload = self._build_payload(
                snapshot=snapshot_after,
                grouped=grouped_after,
                intent=effective_intent,
                detected_intent=detected_intent,
                confidence=confidence,
                scores=scores,
                actions=actions,
                mode="apply" if effective_apply else "dry_run",
                include_all_apps=False,
                feedback=feedback,
            )
            stability_event = self._enforce_stability_guard(payload)
            if stability_event:
                payload["stability_event"] = stability_event
                payload["summary"]["stability_guard_triggered"] = True
                payload["status"] = "safety_restored"
            self.last_result = payload
            return payload

    def _build_feedback(
        self,
        before_snapshot: dict[str, Any],
        after_snapshot: dict[str, Any],
        before_grouped: dict[str, Any],
        after_grouped: dict[str, Any],
        actions: list[str],
        mode: str,
        performance_before: dict[str, float] | None = None,
        performance_after: dict[str, float] | None = None,
        predicted_intent: str = "Browsing",
        effective_intent: str = "Browsing",
        confidence: int = 0,
    ) -> dict[str, Any]:
        before_focus = self._focus_metrics(before_snapshot, before_grouped)
        after_focus = self._focus_metrics(after_snapshot, after_grouped)
        cpu_delta = round(after_snapshot.get("cpu_total", 0.0) - before_snapshot.get("cpu_total", 0.0), 1)
        raw_focus_cpu_delta = after_focus["cpu_percent"] - before_focus["cpu_percent"]
        focus_cpu_delta = round(max(-100.0, min(100.0, raw_focus_cpu_delta)), 1)
        focus_mem_delta = round(after_focus["memory_mb"] - before_focus["memory_mb"], 1)
        focus_note = f" Focus CPU {before_focus['cpu_percent']:.1f}% -> {after_focus['cpu_percent']:.1f}%."
        performance_feedback = self.scheduler.evaluate_performance(
            performance_before or {"cpu": before_snapshot.get("cpu_total", 0.0), "memory": before_snapshot.get("ram_percent", 0.0)},
            performance_after or {"cpu": after_snapshot.get("cpu_total", 0.0), "memory": after_snapshot.get("ram_percent", 0.0)},
        )

        if mode != "apply":
            result = "no_feedback"
            summary = "Feedback loop is idle because this cycle ran in dry-run mode."
        elif not actions:
            result = "no_change"
            summary = "No scheduling actions ran this cycle, so there was nothing to measure."
        else:
            result = performance_feedback["result"]
            if result == "improved":
                summary = (
                    f"Load dropped after scheduling: sampled CPU {performance_feedback['before']['cpu']:.1f}% -> "
                    f"{performance_feedback['after']['cpu']:.1f}% and memory {performance_feedback['before']['memory']:.1f}% -> "
                    f"{performance_feedback['after']['memory']:.1f}%.{focus_note}"
                )
            elif result == "regressed":
                summary = (
                    f"Load rose after scheduling: sampled CPU {performance_feedback['before']['cpu']:.1f}% -> "
                    f"{performance_feedback['after']['cpu']:.1f}% and memory {performance_feedback['before']['memory']:.1f}% -> "
                    f"{performance_feedback['after']['memory']:.1f}%.{focus_note}"
                )
            else:
                summary = (
                    f"Performance stayed roughly flat after scheduling: sampled CPU {performance_feedback['before']['cpu']:.1f}% -> "
                    f"{performance_feedback['after']['cpu']:.1f}% and memory {performance_feedback['before']['memory']:.1f}% -> "
                    f"{performance_feedback['after']['memory']:.1f}%.{focus_note}"
                )

        feedback = {
            "timestamp": time.time(),
            "enabled": mode == "apply",
            "result": result,
            "outcome": result,
            "summary": summary,
            "predicted_intent": predicted_intent,
            "effective_intent": effective_intent,
            "confidence": confidence,
            "active_app": before_grouped.get("active_app"),
            "matched_processes": list(before_grouped.get("matched_processes", []))[:5],
            "focus_app": str(before_grouped.get("matched_processes", [""])[0] or before_grouped.get("active_app") or "").lower(),
            "previous_priority_level": self._aggression_to_priority_level(self.scheduler.adaptive_aggression),
            "before": {
                "cpu_total": round(before_snapshot.get("cpu_total", 0.0), 1),
                "ram_percent": round(before_snapshot.get("ram_percent", 0.0), 1),
                "focus_cpu_percent": before_focus["cpu_percent"],
                "focus_memory_mb": before_focus["memory_mb"],
            },
            "after": {
                "cpu_total": round(after_snapshot.get("cpu_total", 0.0), 1),
                "ram_percent": round(after_snapshot.get("ram_percent", 0.0), 1),
                "focus_cpu_percent": after_focus["cpu_percent"],
                "focus_memory_mb": after_focus["memory_mb"],
            },
            "delta": {
                "cpu_total": cpu_delta,
                "focus_cpu_percent": focus_cpu_delta,
                "focus_memory_mb": focus_mem_delta,
            },
            "performance": performance_feedback,
            "adaptive_aggression": self.scheduler.adaptive_aggression,
        }
        return feedback

    def _aggression_to_priority_level(self, aggression: int) -> str:
        if aggression <= 0:
            return "normal"
        if aggression == 1:
            return "below"
        return "idle"

    def _resource_metrics(
        self,
        snapshot: dict[str, Any],
        feedback: dict[str, Any],
        action_details: list[dict[str, Any]],
    ) -> dict[str, Any]:
        verified = len([item for item in action_details if item.get("status") == "applied"])
        warnings = len([item for item in action_details if item.get("status") == "warning"])
        changed = len(action_details)
        cpu_total = float(snapshot.get("cpu_total", 0.0) or 0.0)
        ram_percent = float(snapshot.get("ram_percent", 0.0) or 0.0)
        gpu_percent = float(snapshot.get("gpu_percent", 0.0) or 0.0)
        reliability = 100 if changed == 0 else max(0, round((verified / max(1, changed)) * 100) - warnings * 5)
        balance = max(0, round(100 - ((cpu_total * 0.45) + (ram_percent * 0.35) + (gpu_percent * 0.20))))
        effectiveness_map = {
            "improved": 85,
            "stable": 65,
            "no_change": 50,
            "no_feedback": 40,
            "regressed": 20,
        }
        return {
            "execution_reliability": reliability,
            "resource_balance": balance,
            "effectiveness_score": effectiveness_map.get(str(feedback.get("result", "no_feedback")), 40),
            "focus_delta_cpu": feedback.get("delta", {}).get("focus_cpu_percent", 0.0),
            "focus_delta_memory_mb": feedback.get("delta", {}).get("focus_memory_mb", 0.0),
        }

    def _enforce_stability_guard(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        feedback = payload.get("feedback", {})
        system_after = feedback.get("after", {})
        perf = (feedback.get("performance") or {}).get("delta", {})
        risk = (self.scheduler.last_stability_assessment or {}).get("risk", "low")

        severe_regression = (
            payload.get("mode") == "apply"
            and (
                float(system_after.get("cpu_total", 0.0) or 0.0) >= 95.0
                or float(system_after.get("ram_percent", 0.0) or 0.0) >= 94.0
                or float(perf.get("cpu", 0.0) or 0.0) >= 12.0
            )
        )
        guarded_regression = (
            payload.get("mode") == "apply"
            and str(feedback.get("result")) == "regressed"
            and risk == "high"
        )

        if not severe_regression and not guarded_regression:
            self.last_stability_event = None
            return None

        self.scheduler.restore_all(verbose=False)
        self.scheduler.adaptive_aggression = max(0, self.scheduler.adaptive_aggression - 1)
        event = {
            "triggered": True,
            "level": "emergency" if severe_regression else "guarded",
            "risk": risk,
            "message": "Safety guard restored previous scheduling changes and reduced aggression for the next cycle.",
        }
        self.last_stability_event = event
        return event

    def _focus_metrics(self, snapshot: dict[str, Any], grouped: dict[str, Any]) -> dict[str, float]:
        active_name = str(grouped.get("active_app") or "").lower()
        cpu_total = 0.0
        memory_total = 0.0

        for app in grouped.get("apps", []):
            name = str(app.get("name") or "").lower()
            if app.get("focus") or (active_name and active_name in name):
                cpu_total += float(app.get("cpu_percent", 0.0))
                memory_total += float(app.get("memory_mb", 0.0))

        if cpu_total == 0.0 and grouped.get("grouped_apps"):
            for app in grouped.get("grouped_apps", []):
                name = str(app.get("name") or "").lower()
                if app.get("focus") or (active_name and active_name in name):
                    cpu_total += float(app.get("cpu_percent", 0.0))
                    memory_total += float(app.get("memory_mb", 0.0))

        if cpu_total == 0.0 and snapshot.get("top_procs"):
            for proc in snapshot.get("top_procs", [])[:3]:
                cpu_total += float(proc.get("cpu", 0.0))
                memory_total += float(proc.get("ram_mb", 0.0))

        return {
            "cpu_percent": round(cpu_total, 1),
            "memory_mb": round(memory_total, 1),
        }

    def _update_adaptive_aggression(
        self,
        feedback: dict[str, Any],
        intent: str,
        confidence: int,
    ) -> int:
        result = feedback.get("result")
        current = self.scheduler.adaptive_aggression
        ml_recommendation = predict_optimal_aggression(feedback, intent, confidence, current, self.feedback_history)

        if result == "regressed":
            heuristic_target = min(2, current + 1)
        elif result == "improved":
            heuristic_target = max(0, current - 1)
        else:
            heuristic_target = current

        blended_target = round((heuristic_target + ml_recommendation) / 2)
        self.scheduler.adaptive_aggression = max(0, min(2, blended_target))
        feedback["ml_recommended_aggression"] = ml_recommendation
        return self.scheduler.adaptive_aggression

    def _build_payload(
        self,
        snapshot: dict[str, Any],
        grouped: dict[str, Any],
        intent: str,
        detected_intent: str,
        confidence: int,
        scores: dict[str, Any],
        actions: list[str],
        mode: str,
        include_all_apps: bool,
        feedback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        action_details = list(self.scheduler.last_action_details)
        decision_logs = list(getattr(self.scheduler, "last_decision_logs", []))
        intelligence = dict(self.detector.last_analysis or {})
        permission_status = self.permission_manager.status_payload(self.is_privileged)
        verified_count = len([item for item in action_details if item.get("status") == "applied"])
        dry_run_count = len([item for item in action_details if item.get("status") == "dry_run"])
        warning_count = len([item for item in action_details if item.get("status") == "warning"])
        partial_apply = mode == "apply" and warning_count > 0 and verified_count > 0
        admin_needed = any(
            ("root required" in item.get("message", "").lower())
            or ("admin required" in item.get("message", "").lower())
            or ("needs root" in item.get("message", "").lower())
            for item in action_details
        )
        top_processes = [
            {
                "pid": proc["pid"],
                "name": normalize_name(proc["name"]),
                "cpu_percent": proc["cpu"],
                "memory_mb": proc["ram_mb"],
                "nice": proc["nice"],
            }
            for proc in snapshot.get("top_procs", [])
        ]
        payload = {
            "cycle": self.cycle,
            "platform": self.platform,
            "is_privileged": self.is_privileged,
            "dry_run": mode != "apply",
            "mode": mode,
            "execution_mode": "Dry-run / simulated" if mode != "apply" else "Real / live apply",
            "active_app": grouped["active_app"],
            "matched_processes": grouped["matched_processes"],
            "app_count": grouped["count"],
            "grouped_count": grouped["grouped_count"],
            "apps": grouped["apps"],
            "grouped_apps": grouped["grouped_apps"],
            "intent": intent,
            "detected_intent": detected_intent,
            "confidence": confidence,
            "scores": scores,
            "intelligence": intelligence,
            "actions": actions,
            "action_details": action_details,
            "decision_logs": decision_logs,
            "workload_profile": self.get_workload_profile(),
            "top_processes": top_processes,
            "system": {
                "cpu_total": snapshot.get("cpu_total", 0.0),
                "gpu_percent": snapshot.get("gpu_percent", 0.0),
                "ram_percent": snapshot.get("ram_percent", 0.0),
                "ram_available_mb": snapshot.get("ram_available_mb", 0.0),
                "cpu_temp": snapshot.get("cpu_temp", "N/A"),
                "cpu_per_core": snapshot.get("cpu_per_core", []),
                "history": snapshot.get("history", []),
                "timestamp": snapshot.get("timestamp"),
            },
            "summary": {
                "high_priority": len([a for a in actions if "🔼" in a]),
                "low_priority": len([a for a in actions if "🔽" in a]),
                "changed": len(actions),
                "access_denied": len([a for a in actions if "⚠️" in a]),
                "verified": verified_count,
                "dry_run_changes": dry_run_count,
                "warnings": warning_count,
                "adaptive_aggression": self.scheduler.adaptive_aggression,
                "focus_mode_enabled": self.scheduler.focus_mode_enabled,
                "zero_lag_enabled": self.scheduler.zero_lag_enabled,
            },
            "verification": {
                "mode": "partial_live" if partial_apply else ("live" if mode == "apply" else "dry_run"),
                "is_live": mode == "apply",
                "is_privileged": self.is_privileged,
                "partial_live": partial_apply,
                "verified_changes": verified_count,
                "dry_run_changes": dry_run_count,
                "warnings": warning_count,
                "top_rule": action_details[0]["reason"] if action_details else None,
                "proof_ready": (verified_count + warning_count) > 0,
            },
            "feedback": feedback or {
                "enabled": False,
                "result": "no_feedback",
                "summary": "Feedback loop has not run yet.",
                "adaptive_aggression": self.scheduler.adaptive_aggression,
            },
            "performance_comparison": build_performance_comparison(feedback or {}, snapshot, dry_run=mode != "apply"),
            "resource_metrics": self._resource_metrics(snapshot, feedback or {}, action_details),
            "stability": {
                "assessment": dict(self.scheduler.last_stability_assessment or {}),
                "last_event": self.last_stability_event,
            },
            "safety": {
                "safe_mode_enabled": True,
                "protected_processes": self.scheduler.protected_process_report(),
                "suspended_processes": dict(self.scheduler.suspended_processes),
            },
            "explanation": {
                "decision_system": "Context-aware decision system",
                "inference": "Behavior-based inference with heuristic guardrails",
                "mode": "Dry-run / simulated" if mode != "apply" else "Real / live apply",
            },
            "security": permission_status.get("security_posture", {}),
            "controls": self.get_control_state(),
            "capabilities": self.capabilities,
            "requires_admin": admin_needed,
            "status": "optimized" if actions else "observed",
        }
        if include_all_apps:
            payload["all_apps"] = grouped["all_apps"]
        return payload


service = NeuroSchedService()


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "platform": platform.system(),
            "is_privileged": service.is_privileged,
            "live_apply": service.live_apply_enabled,
            "dry_run": not service.live_apply_enabled,
        }
    )


@app.route("/profile", methods=["GET", "POST", "OPTIONS"])
def profile():
    if request.method == "OPTIONS":
        return ("", 204)
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        return jsonify(service.set_workload_profile(payload))
    return jsonify(service.get_workload_profile())


@app.route("/controls", methods=["GET", "POST", "OPTIONS"])
def controls():
    if request.method == "OPTIONS":
        return ("", 204)
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        try:
            return jsonify(service.update_controls(payload))
        except ConsentRequiredError:
            return jsonify(
                {
                    "error": "consent_required",
                    "risk_summary": RISK_SUMMARY,
                    "permissions_endpoint": "/permissions",
                }
            ), 403
    return jsonify(service.get_control_state())


@app.route("/permissions", methods=["GET", "POST", "OPTIONS"])
def permissions():
    if request.method == "OPTIONS":
        return ("", 204)
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        if payload.get("revoke"):
            service.permission_manager.revoke_optimization_consent()
            service.live_apply_enabled = False
            service.scheduler.dry_run = True
            body = service.permission_manager.status_payload(service.is_privileged)
            body["revoked"] = True
            return jsonify(body)
        opt = bool(payload.get("optimization_consent"))
        ack = bool(payload.get("acknowledge_risks"))
        if opt and not ack:
            return jsonify(
                {"error": "must_acknowledge_risks", "risk_summary": RISK_SUMMARY},
            ), 400
        try:
            if opt and ack:
                service.permission_manager.grant_optimization_consent(
                    True,
                    app_build=str(payload.get("app_build", "dashboard")),
                )
        except ValueError as exc:
            return jsonify({"error": "invalid_consent", "detail": str(exc)}), 400
        return jsonify(service.permission_manager.status_payload(service.is_privileged))
    return jsonify(service.permission_manager.status_payload(service.is_privileged))


@app.route("/")
def index():
    if UI_FILE.exists():
        return send_file(UI_FILE)
    return jsonify(
        {
            "status": "ok",
            "message": "NeuroSched backend is running.",
            "routes": ["/", "/health", "/status", "/apps", "/optimize", "/permissions", "/controls"],
        }
    )


@app.route("/<path:filename>")
def serve_frontend_assets(filename):
    if FRONTEND_DIR.is_dir() and (FRONTEND_DIR / filename).exists():
        return send_from_directory(FRONTEND_DIR, filename)
    # Fallback to base dir for legacy files if missing in frontend
    if (BASE_DIR / filename).exists():
        return send_from_directory(BASE_DIR, filename)
    return jsonify({"error": "not_found"}), 404


@app.route("/status")
def status():
    if service.last_result is not None:
        return jsonify(service.last_result)
    return jsonify(service.observe())


@app.route("/apps")
def apps():
    return jsonify(service.observe())


@app.route("/optimize")
def optimize():
    return jsonify(service.run_cycle(apply_changes=True))


def main() -> None:
    host = os.environ.get("NEUROSCHED_HOST", "127.0.0.1")
    port = int(os.environ.get("NEUROSCHED_PORT", "8501"))
    threads = int(os.environ.get("NEUROSCHED_THREADS", "8"))
    use_dev_server = os.environ.get("NEUROSCHED_USE_FLASK_DEV", "").strip().lower() in {"1", "true", "yes"}
    if use_dev_server or serve is None:
        app.run(host=host, port=port, debug=False)
        return
    serve(app, host=host, port=port, threads=threads)


if __name__ == "__main__":
    main()
