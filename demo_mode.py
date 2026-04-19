from __future__ import annotations

from collections import deque
from typing import Any


class DemoMonitor:
    def __init__(self, feedback_history: list[dict[str, Any]], history_size: int = 20):
        self.feedback_history = [item for item in feedback_history if isinstance(item, dict)] or [self._default_entry()]
        self.history = deque(maxlen=history_size)
        self.index = 0
        self.current_entry = self.feedback_history[0]

    def snapshot(self) -> dict[str, Any]:
        entry = self.feedback_history[self.index % len(self.feedback_history)]
        self.current_entry = entry
        self.index += 1

        before = entry.get("before") or {}
        cpu_total = round(float(before.get("cpu_total", 0.0) or 0.0), 1)
        ram_percent = round(float(before.get("ram_percent", 0.0) or 0.0), 1)
        focus_cpu = max(2.0, round(float(before.get("focus_cpu_percent", 0.0) or 0.0), 1))
        focus_memory = max(128.0, round(float(before.get("focus_memory_mb", 512.0) or 512.0), 1))
        active_app = str(entry.get("active_app") or entry.get("focus_app") or "Demo Focus App")
        matched_processes = entry.get("matched_processes") if isinstance(entry.get("matched_processes"), list) else []
        process_names = [str(name).strip() for name in matched_processes if str(name).strip()] or [active_app.lower()]

        all_procs: dict[int, dict[str, Any]] = {}
        top_procs: list[dict[str, Any]] = []
        for offset, name in enumerate(process_names[:6], start=1):
            cpu_share = round(max(1.0, focus_cpu / max(1, min(len(process_names), 3))) if offset <= 3 else 1.0, 1)
            ram_share = round(max(96.0, focus_memory / max(1, min(len(process_names), 2))) if offset <= 2 else 128.0, 1)
            proc = {
                "pid": 2000 + offset + (self.index * 10),
                "name": name,
                "cpu": cpu_share,
                "ram_mb": ram_share,
                "nice": 0,
                "status": "running",
                "username": "demo",
            }
            all_procs[proc["pid"]] = proc
            top_procs.append(proc)

        background = [
            {"pid": 2991 + self.index, "name": "backupd", "cpu": 2.0, "ram_mb": 180.0, "nice": 0, "status": "sleeping", "username": "demo"},
            {"pid": 2992 + self.index, "name": "spotify", "cpu": 1.2, "ram_mb": 220.0, "nice": 0, "status": "sleeping", "username": "demo"},
        ]
        for proc in background:
            all_procs[proc["pid"]] = proc
            top_procs.append(proc)

        snapshot = {
            "cpu_total": cpu_total,
            "cpu_per_core": [cpu_total] * 4,
            "gpu_percent": 0.0,
            "ram_percent": ram_percent,
            "ram_available_mb": round(max(512.0, 16000.0 * (1.0 - (ram_percent / 100.0))), 1),
            "cpu_temp": "N/A",
            "top_procs": sorted(top_procs, key=lambda item: float(item.get("cpu", 0.0)), reverse=True)[:8],
            "all_procs": all_procs,
            "active_window": active_app,
            "platform": "Demo",
            "timestamp": entry.get("timestamp"),
            "window_activity": {"detected": [{"label": active_app, "title": active_app}]},
        }

        self.history.append(
            {
                "timestamp": entry.get("timestamp"),
                "cpu_total": cpu_total,
                "ram_percent": ram_percent,
                "gpu_percent": 0.0,
                "cpu_temp": "N/A",
            }
        )
        snapshot["history"] = list(self.history)
        return snapshot

    def feedback_for_cycle(self) -> dict[str, Any]:
        return dict(self.current_entry)

    def demo_history_until_current_cycle(self) -> list[dict[str, Any]]:
        return self.feedback_history[: max(1, self.index)]

    def _default_entry(self) -> dict[str, Any]:
        return {
            "timestamp": 0,
            "result": "no_feedback",
            "predicted_intent": "Browsing",
            "effective_intent": "Browsing",
            "confidence": 60,
            "active_app": "Demo Browser",
            "matched_processes": ["chrome"],
            "before": {
                "cpu_total": 24.0,
                "ram_percent": 48.0,
                "focus_cpu_percent": 12.0,
                "focus_memory_mb": 640.0,
            },
            "after": {
                "cpu_total": 22.0,
                "ram_percent": 47.0,
                "focus_cpu_percent": 10.0,
                "focus_memory_mb": 620.0,
            },
            "delta": {
                "cpu_total": -2.0,
                "focus_cpu_percent": -2.0,
                "focus_memory_mb": -20.0,
            },
            "performance": {
                "before": {"cpu": 24.0, "memory": 48.0},
                "after": {"cpu": 22.0, "memory": 47.0},
                "delta": {"cpu": -2.0, "memory": -1.0},
                "result": "improved",
            },
        }
