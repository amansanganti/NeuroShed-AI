"""
scheduler.py — Resource Scheduler
THE REAL OS CONTROL ENGINE.

What this actually does when live mode is on (not dry-run):
  Linux   → nice/renice + cgroups v1/v2 for CPU quota + memory limits
  Windows → SetPriorityClass + SetProcessAffinityMask (background → last CPU)
  macOS   → nice/renice + /usr/bin/taskpolicy (-b PRIO_DARWIN_BG, -c background for idle)

Requires root/Administrator for changing other users' processes and for some boosts.
Use sudo python3 backend.py (or main.py) on macOS/Linux for strongest control.
"""

import os
import json
import platform
import subprocess
import time
import re
import signal
import getpass
import psutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from app_config import load_priority_scoring_config
from ml_intent import predict_intent_scores

PLATFORM = platform.system()
BASE_DIR = Path(__file__).resolve().parent
SCHEDULER_CONFIG_PATH = BASE_DIR / "config" / "scheduler_rules.json"
SCORING_STATE_PATH = BASE_DIR / "scoring_state.json"


# ─── PRIORITY LEVELS ──────────────────────────────────────────────────────────

if PLATFORM == 'Windows':
    try:
        import win32process
        import win32con
        import win32api
        import win32job
        WIN32_AVAILABLE = True
    except ImportError:
        WIN32_AVAILABLE = False

    PRIORITY_MAP = {
        'high'   : 0x00000080,  # HIGH_PRIORITY_CLASS
        'above'  : 0x00008000,  # ABOVE_NORMAL_PRIORITY_CLASS
        'normal' : 0x00000020,  # NORMAL_PRIORITY_CLASS
        'below'  : 0x00004000,  # BELOW_NORMAL_PRIORITY_CLASS
        'idle'   : 0x00000040,  # IDLE_PRIORITY_CLASS
    }
else:
    # Linux / macOS: nice values (-20 = highest, 19 = lowest, 0 = default)
    PRIORITY_MAP = {
        'high'   : -15,
        'above'  : -5,
        'normal' : 0,
        'below'  : 5,
        'idle'   : 15,
    }

DEFAULT_INTENT_RULES = {
    'Gaming': {
        r'valorant|csgo|cs2|minecraft|fortnite|league|gta|steam_api|gameoverlay': 'high',
        r'discord':                                                                 'above',
        r'chrome|firefox|edge|brave|opera':                                        'idle',
        r'torrent|backup|update|antivirus|onedrive|dropbox':                       'idle',
        r'steam(?!_api|web)':                                                      'below',
    },
    'Meeting': {
        r'zoom|teams|webex|skype|whereby|jitsi':                                   'high',
        r'chrome|firefox|edge':                                                    'above',  # for meeting docs
        r'slack':                                                                   'normal',
        r'spotify|music|vlc|mpv':                                                  'idle',
        r'torrent|backup|update|onedrive|dropbox':                                 'idle',
        r'steam|game|valorant|minecraft':                                          'idle',
    },
    'Coding': {
        r'code|vscode|vscodium|intellij|pycharm|webstorm|xcode':                   'high',
        r'node|npm|npx|webpack|vite|gulp|grunt':                                   'high',
        r'python|python3|java\b|javac|gcc|g\+\+|make\b|cmake':                    'high',
        r'git\b|git\.exe':                                                          'above',
        r'terminal|konsole|bash|zsh|cmd|powershell':                               'above',
        r'docker|postgres|mysql|mongod|redis':                                     'above',
        r'chrome|firefox|edge':                                                    'normal',
        r'slack|discord|teams':                                                    'below',
        r'spotify|music|vlc':                                                      'below',
        r'torrent|backup|update|onedrive':                                         'idle',
    },
    'Media': {
        r'vlc|mpv|mplayer|plex|jellyfin|kodi':                                     'high',
        r'spotify|spotifyd':                                                        'high',
        r'obs|obs-studio|obs64':                                                    'high',
        r'chrome|firefox|edge':                                                    'above',  # streaming browser
        r'discord|slack':                                                           'normal',
        r'torrent|backup|update|antivirus':                                        'idle',
        r'steam(?!_api)|game':                                                     'below',
    },
    'Browsing': {
        r'chrome|chromium|firefox|edge|brave|safari|opera':                        'above',
        r'slack|discord':                                                           'normal',
        r'torrent|backup|update':                                                  'idle',
    },
    'Productivity': {
        r'notion|obsidian|word|winword|excel|powerpoint|libreoffice':              'high',
        r'figma|photoshop|illustrator|lightroom':                                  'high',
        r'chrome|firefox|edge':                                                    'above',
        r'slack|teams':                                                             'normal',
        r'torrent|backup|update':                                                  'idle',
    },
}

DEFAULT_RAM_LIMITS = {
    'Gaming'      : {'chrome': 800,  'firefox': 800,  'slack': 300,  'spotify': 200},
    'Meeting'     : {'spotify': 250, 'steam': 300,    'torrent': 100},
    'Coding'      : {'spotify': 250, 'slack': 350,    'discord': 300},
    'Media'       : {'steam': 300,   'torrent': 100},
    'Browsing'    : {},
    'Productivity': {'steam': 300,   'torrent': 100,  'spotify': 250},
}


def load_scheduler_config():
    try:
        with SCHEDULER_CONFIG_PATH.open('r', encoding='utf-8') as handle:
            payload = json.load(handle)
        intent_rules = payload.get('intent_rules') or DEFAULT_INTENT_RULES
        ram_limits = payload.get('ram_limits') or DEFAULT_RAM_LIMITS
        return intent_rules, ram_limits
    except Exception:
        return DEFAULT_INTENT_RULES, DEFAULT_RAM_LIMITS


INTENT_RULES, RAM_LIMITS = load_scheduler_config()
PRIORITY_SCORING_CONFIG = load_priority_scoring_config()

PROFILE_PRIORITY_LEVELS = ['high', 'above', 'normal', 'below', 'idle']
CPU_LIMIT_BY_LEVEL = {
    'below': 40,
    'idle': 20,
}
FOCUS_RAM_LIMITS_MB = {
    'browser': 900,
    'communication': 600,
    'media': 450,
    'launcher': 500,
}
INTENT_ALIASES = {
    'coding': 'Coding',
    'development': 'Coding',
    'developer': 'Coding',
    'programming': 'Coding',
    'meeting': 'Meeting',
    'calls': 'Meeting',
    'call': 'Meeting',
    'browsing': 'Browsing',
    'browser': 'Browsing',
    'media': 'Media',
    'streaming': 'Media',
    'gaming': 'Gaming',
    'game': 'Gaming',
    'productivity': 'Productivity',
    'work': 'Productivity',
}

SYSTEM_PROCESS_NAMES = {
    'system',
    'system idle process',
    'idle',
    'registry',
    'services.exe',
    'svchost.exe',
    'csrss.exe',
    'wininit.exe',
    'winlogon.exe',
    'smss.exe',
    'launchd',
    'kernel_task',
    'audio',
    'vtencoder',
    'sandbox',
    'neurosched',
}

PROTECTED_SUBSTRINGS = (
    'python',
    'flask',
    'terminal',
    'iterm',
    'taskmgr',
    'activity monitor',
    'controlcenter',
    'windowserver',
    'loginwindow',
    'coreaudiod',
    'bluetooth',
    'audio',
    'vtencoder',
    'sandbox',
)

STABILITY_THRESHOLDS = {
    'cpu_high': 93.0,
    'cpu_guarded': 82.0,
    'ram_high': 92.0,
    'ram_guarded': 84.0,
    'temp_high': 87.0,
    'temp_guarded': 80.0,
    'ram_available_low_mb': 500.0,
}

MAX_ACTIONS_BY_RISK = {
    'low': 12,
    'guarded': 8,
    'high': 4,
}

MAX_ZERO_LAG_SUSPENDS_BY_RISK = {
    'low': 5,
    'guarded': 3,
    'high': 0,
}


class ResourceScheduler:
    def __init__(self, dry_run=False, logger=None):
        self.dry_run = dry_run
        self.logger  = logger
        self.platform = PLATFORM
        self.original_priorities = {}   # pid → original nice/priority (for restore)
        self._cgroup_created = set()    # track cgroups we created (Linux only)
        self._cpu_cgroup_created = set()
        self.last_action_details = []
        self.zero_lag_enabled = False
        self.focus_mode_enabled = False
        self.suspended_processes = {}
        self.adaptive_aggression = 0
        self.last_performance_feedback = {}
        self.last_intelligence = {}
        self.base_priority_scoring = json.loads(json.dumps(PRIORITY_SCORING_CONFIG))
        self.priority_scoring = self._load_priority_scoring_state()
        self.last_priority_scores = {}
        self.last_ranked_processes = []
        self.last_decision_logs = []
        self.last_stability_assessment = {}
        self._darwin_bg_pids: set[int] = set()
        self.original_affinities: dict[int, int] = {}
        self.windows_jobs = {}
        try:
            self.current_user = getpass.getuser().strip().lower()
        except Exception:
            self.current_user = ""

    def protected_process_report(self):
        names = sorted(SYSTEM_PROCESS_NAMES)
        substrings = sorted(PROTECTED_SUBSTRINGS)
        return {
            "always_protected_names": names,
            "protected_name_count": len(names),
            "protected_patterns": substrings,
            "protected_pattern_count": len(substrings),
        }

    # ─── MAIN ENTRY ───────────────────────────────────────────────────────────

    def apply(self, snapshot, intent, confidence, workload_profile=None, history=None):
        """
        Apply OS resource changes based on detected intent.
        Returns list of human-readable action strings.
        """
        actions = []
        self.last_action_details = []
        self.last_priority_scores = {}
        self.last_ranked_processes = []
        self.last_decision_logs = []
        procs   = snapshot.get('all_procs', {})
        effective_intent = self.resolve_effective_intent(intent, workload_profile)
        rules   = INTENT_RULES.get(effective_intent, INTENT_RULES['Browsing'])
        ram_map = RAM_LIMITS.get(effective_intent, {})
        profile_rules = self._compile_profile_rules(workload_profile)
        history = history or []
        system_state = {
            'cpu_total': float(snapshot.get('cpu_total', 0.0) or 0.0),
            'ram_percent': float(snapshot.get('ram_percent', 0.0) or 0.0),
            'gpu_percent': float(snapshot.get('gpu_percent', 0.0) or 0.0),
            'intent': effective_intent,
            'confidence': confidence,
        }
        stability = self.assess_stability(snapshot)
        self.last_stability_assessment = stability
        mutation_budget = int(stability.get('max_actions', MAX_ACTIONS_BY_RISK['low']))
        active_window_tokens = self._tokenize_active_window(snapshot.get('active_window', ''))
        ml_intent_scores = self._analysis_intent_scores()

        compiled_rules = {re.compile(pat, re.I): lvl for pat, lvl in rules.items()}
        scored_candidates = []

        for pid, info in procs.items():
            name = info['name']
            normalized_name = self._normalize_name(name)
            if not normalized_name or self._is_protected_process(normalized_name):
                continue
            matched_priority_level = None
            source = 'ml rank'

            ml_priority_level = self._ml_priority_level(normalized_name, effective_intent, confidence, ml_intent_scores)
            if ml_priority_level is not None:
                matched_priority_level = ml_priority_level

            if matched_priority_level is None:
                for regex, priority_level, source in profile_rules:
                    if regex.search(name):
                        matched_priority_level = priority_level
                        break

            if matched_priority_level is None:
                for regex, priority_level in compiled_rules.items():
                    if regex.search(name):
                        matched_priority_level = priority_level
                        source = 'intent rule'
                        break   # first matching rule wins

            if matched_priority_level is None:
                matched_priority_level = 'normal'

            is_foreground = self._matches_focus_context(name, active_window_tokens)
            score_details = self.compute_priority_score(info, system_state, history)
            if is_foreground:
                score_details['score'] = round(min(100.0, float(score_details['score']) + 10.0), 1)
            scored_candidates.append(
                {
                    'pid': pid,
                    'name': name,
                    'process': info,
                    'base_level': matched_priority_level,
                    'source': source,
                    'is_foreground': is_foreground,
                    'score_details': score_details,
                }
            )

            if self.platform in {'Linux', 'Darwin', 'Windows'}:
                for app_pattern, limit_mb in ram_map.items():
                    if re.search(app_pattern, name, re.I):
                        action = self._set_ram_limit_action(
                            pid,
                            name,
                            limit_mb,
                            reason=f'intent rule: {effective_intent}',
                        )
                        if action:
                            actions.append(action["message"])
                            self.last_action_details.append(action)
                        break

        ranked_candidates = self._rank_processes(scored_candidates)
        self.last_ranked_processes = ranked_candidates

        for candidate in ranked_candidates:
            if mutation_budget <= 0:
                break
            pid = candidate['pid']
            info = candidate['process']
            name = candidate['name']
            current_nice = info.get('nice', 0)
            resolved_level, score_details = self._resolve_ranked_priority(candidate, len(ranked_candidates))
            self.last_priority_scores[pid] = score_details
            adaptive_reason = self._priority_reason(candidate['source'], candidate['base_level'], resolved_level, score_details)
            decision_reason = self._explain_decision(candidate, score_details, resolved_level)
            decision_entry = {
                "pid": pid,
                "name": name,
                "score": score_details.get("score", 0.0),
                "priority": resolved_level,
                "reason": decision_reason,
                "rank": score_details.get("rank"),
                "rank_bucket": score_details.get("rank_bucket"),
            }
            self.last_decision_logs.append(decision_entry)
            if self.logger:
                self.logger.log_decision(
                    {"name": name, "pid": pid},
                    score_details.get("score", 0.0),
                    resolved_level,
                    decision_reason,
                )
            action = self._set_priority(pid, name, resolved_level, current_nice, reason=adaptive_reason)
            if action:
                action["decision_score"] = score_details.get("score", 0.0)
                action["decision_reason"] = decision_reason
                action["assigned_priority"] = resolved_level
                actions.append(action["message"])
                self.last_action_details.append(action)
                mutation_budget -= 1
                if mutation_budget <= 0:
                    continue
                cpu_action = self._set_cpu_limit(pid, name, resolved_level, reason=adaptive_reason)
                if cpu_action:
                    cpu_action["decision_score"] = score_details.get("score", 0.0)
                    cpu_action["decision_reason"] = decision_reason
                    cpu_action["assigned_priority"] = resolved_level
                    actions.append(cpu_action["message"])
                    self.last_action_details.append(cpu_action)
                    mutation_budget -= 1

        focus_actions = self._apply_focus_mode(snapshot, effective_intent, procs, workload_profile, mutation_budget, stability)
        actions.extend([item["message"] for item in focus_actions])
        self.last_action_details.extend(focus_actions)
        mutation_budget = max(0, mutation_budget - len(focus_actions))

        suspension_actions = self._apply_zero_lag(snapshot, effective_intent, procs, workload_profile, mutation_budget, stability)
        actions.extend([item["message"] for item in suspension_actions])
        self.last_action_details.extend(suspension_actions)

        if self.logger:
            for a in actions:
                self.logger.log(f"[{intent}] {a}")

        return actions

    def assess_stability(self, snapshot):
        cpu_total = float(snapshot.get('cpu_total', 0.0) or 0.0)
        ram_percent = float(snapshot.get('ram_percent', 0.0) or 0.0)
        ram_available_mb = float(snapshot.get('ram_available_mb', 0.0) or 0.0)
        cpu_temp = snapshot.get('cpu_temp', 'N/A')
        active_window = str(snapshot.get('active_window', '') or '').strip()

        reasons = []
        risk = 'low'
        if cpu_total >= STABILITY_THRESHOLDS['cpu_guarded'] or ram_percent >= STABILITY_THRESHOLDS['ram_guarded']:
            risk = 'guarded'
        if cpu_total >= STABILITY_THRESHOLDS['cpu_high'] or ram_percent >= STABILITY_THRESHOLDS['ram_high']:
            risk = 'high'
        if cpu_temp != 'N/A':
            try:
                cpu_temp = float(cpu_temp)
                if cpu_temp >= STABILITY_THRESHOLDS['temp_guarded']:
                    risk = 'guarded' if risk == 'low' else risk
                if cpu_temp >= STABILITY_THRESHOLDS['temp_high']:
                    risk = 'high'
            except (TypeError, ValueError):
                cpu_temp = 'N/A'
        if ram_available_mb and ram_available_mb <= STABILITY_THRESHOLDS['ram_available_low_mb']:
            risk = 'high' if risk != 'high' else risk
            reasons.append('low free RAM')
        if not active_window or active_window.lower().startswith('unknown'):
            if risk == 'low':
                risk = 'guarded'
            reasons.append('active app is not confidently known')
        if cpu_total >= STABILITY_THRESHOLDS['cpu_guarded']:
            reasons.append('high CPU load')
        if ram_percent >= STABILITY_THRESHOLDS['ram_guarded']:
            reasons.append('high memory load')
        if cpu_temp != 'N/A' and isinstance(cpu_temp, float) and cpu_temp >= STABILITY_THRESHOLDS['temp_guarded']:
            reasons.append('high CPU temperature')

        return {
            'risk': risk,
            'reasons': reasons,
            'allow_zero_lag_suspend': risk != 'high' and bool(active_window) and not active_window.lower().startswith('unknown'),
            'max_actions': MAX_ACTIONS_BY_RISK[risk],
            'max_zero_lag_suspends': MAX_ZERO_LAG_SUSPENDS_BY_RISK[risk],
        }

    def apply_intelligence(self, analysis):
        analysis = analysis or {}
        recommendations = analysis.get("recommendations", {})
        self.last_intelligence = analysis

        if "focus_mode" in recommendations:
            self.focus_mode_enabled = bool(recommendations["focus_mode"])
        if "zero_lag" in recommendations:
            self.zero_lag_enabled = bool(recommendations["zero_lag"])
            if not self.zero_lag_enabled:
                self._resume_zero_lag_processes(reason="intelligence disabled zero-lag")
        if "adaptive_aggression" in recommendations:
            recommended = int(recommendations["adaptive_aggression"])
            self.adaptive_aggression = max(0, min(2, recommended))

    def measure_performance(self, interval=0.2):
        cpu = psutil.cpu_percent(interval=interval)
        memory = psutil.virtual_memory().percent
        return {
            "cpu": round(cpu, 1),
            "memory": round(memory, 1),
        }

    def evaluate_performance(self, before, after):
        cpu_delta = round(float(after.get("cpu", 0.0)) - float(before.get("cpu", 0.0)), 1)
        memory_delta = round(float(after.get("memory", 0.0)) - float(before.get("memory", 0.0)), 1)

        if cpu_delta <= -3 or memory_delta <= -2:
            result = "improved"
        elif cpu_delta >= 3 or memory_delta >= 2:
            result = "regressed"
        else:
            result = "stable"

        feedback = {
            "before": before,
            "after": after,
            "delta": {
                "cpu": cpu_delta,
                "memory": memory_delta,
            },
            "result": result,
        }
        self.last_performance_feedback = feedback
        return feedback

    def resolve_effective_intent(self, detected_intent, workload_profile=None):
        if not workload_profile:
            return detected_intent

        focus_target = str(workload_profile.get('focus_target_app', '')).strip()
        preferred_intent = self._infer_entry_intent(focus_target) or self._infer_profile_intent(
            workload_profile.get('priority_apps', [])
        )
        return preferred_intent or detected_intent

    def _infer_profile_intent(self, entries):
        for entry in entries:
            inferred = self._infer_entry_intent(entry)
            if inferred:
                return inferred
        return None

    def _infer_entry_intent(self, entry):
        normalized = str(entry).strip().lower()
        if not normalized:
            return None
        if normalized in INTENT_ALIASES:
            return INTENT_ALIASES[normalized]

        for intent_name, rules in INTENT_RULES.items():
            for pattern in rules:
                try:
                    if re.search(pattern, normalized, re.I):
                        return intent_name
                except re.error:
                    continue
        return None

    def _compile_profile_rules(self, workload_profile):
        if not workload_profile:
            return []

        entries = workload_profile.get('priority_apps', [])
        compiled = []
        focus_target = str(workload_profile.get('focus_target_app', '')).strip().lower()

        if focus_target:
            escaped_target = re.escape(focus_target)
            compiled.append((re.compile(escaped_target, re.I), 'high', f'user focus target: {focus_target}'))

        for index, raw_entry in enumerate(entries):
            entry = str(raw_entry).strip().lower()
            if not entry:
                continue

            level = PROFILE_PRIORITY_LEVELS[min(index, len(PROFILE_PRIORITY_LEVELS) - 1)]
            source = f"user priority #{index + 1}: {entry}"
            inferred_intent = INTENT_ALIASES.get(entry)

            if inferred_intent:
                for pattern, default_level in INTENT_RULES.get(inferred_intent, {}).items():
                    resolved_level = self._elevate_level(default_level, level)
                    compiled.append((re.compile(pattern, re.I), resolved_level, source))
                continue

            escaped = re.escape(entry)
            compiled.append((re.compile(escaped, re.I), level, source))

        return compiled

    def _match_profile_target_pids(self, focus_target, processes):
        target = self._normalize_name(focus_target)
        if not target:
            return set()

        target_tokens = self._tokenize_active_window(target)
        escaped_target = re.escape(target)
        matched_pids = set()

        for pid, info in processes.items():
            name = self._normalize_name(info.get('name'))
            if not name or self._is_protected_process(name):
                continue

            if re.search(escaped_target, name, re.I):
                matched_pids.add(pid)
                continue

            process_tokens = self._tokenize_active_window(name)
            if target in process_tokens or process_tokens & target_tokens:
                matched_pids.add(pid)

        return matched_pids

    def _elevate_level(self, existing_level, requested_level):
        existing_rank = PROFILE_PRIORITY_LEVELS.index(existing_level) if existing_level in PROFILE_PRIORITY_LEVELS else 2
        requested_rank = PROFILE_PRIORITY_LEVELS.index(requested_level)
        return PROFILE_PRIORITY_LEVELS[min(existing_rank, requested_rank)]

    def _adapt_priority_level(self, level):
        if self.adaptive_aggression <= 0:
            return level

        if level not in PROFILE_PRIORITY_LEVELS:
            return level

        if level in {'high', 'above'}:
            return level

        index = PROFILE_PRIORITY_LEVELS.index(level)
        adapted_index = min(len(PROFILE_PRIORITY_LEVELS) - 1, index + self.adaptive_aggression)
        return PROFILE_PRIORITY_LEVELS[adapted_index]

    def _raise_priority_level(self, level):
        if level not in PROFILE_PRIORITY_LEVELS:
            return level
        index = PROFILE_PRIORITY_LEVELS.index(level)
        return PROFILE_PRIORITY_LEVELS[max(0, index - 1)]

    def _lower_priority_level(self, level):
        if level not in PROFILE_PRIORITY_LEVELS:
            return level
        index = PROFILE_PRIORITY_LEVELS.index(level)
        return PROFILE_PRIORITY_LEVELS[min(len(PROFILE_PRIORITY_LEVELS) - 1, index + 1)]

    def compute_priority_score(self, process, system_state, history):
        process_cpu = max(0.0, min(100.0, float(process.get('cpu', 0.0) or 0.0)))
        weights = self.priority_scoring.get('weights', {})
        system_load = self._system_load_score(system_state)
        intent_weight = self._intent_weight_score(process, system_state)
        history_score = self._history_score(process, history)

        score = (
            float(weights.get('process_cpu', 0.0)) * process_cpu
            + float(weights.get('intent_weight', 0.0)) * intent_weight
            + float(weights.get('history_score', 0.0)) * history_score
            + float(weights.get('system_load', 0.0)) * system_load
        )

        return {
            'score': round(score, 1),
            'process_cpu': round(process_cpu, 1),
            'intent_weight': round(intent_weight, 1),
            'history_score': round(history_score, 1),
            'system_load': round(system_load, 1),
        }

    def adjust_behavior_from_feedback(self, feedback):
        result = str(feedback.get('result', 'stable')).strip().lower()
        weights = dict(self.priority_scoring.get('weights', {}))
        if not weights:
            return

        changed = False
        if result == 'regressed':
            weights['process_cpu'] = weights.get('process_cpu', 0.0) - 0.04
            weights['intent_weight'] = weights.get('intent_weight', 0.0) - 0.01
            weights['history_score'] = weights.get('history_score', 0.0) + 0.025
            weights['system_load'] = weights.get('system_load', 0.0) + 0.025
            self.adaptive_aggression = max(0, self.adaptive_aggression - 1)
            changed = True
        elif result == 'improved':
            weights['process_cpu'] = weights.get('process_cpu', 0.0) + 0.02
            weights['intent_weight'] = weights.get('intent_weight', 0.0) + 0.015
            weights['history_score'] = weights.get('history_score', 0.0) - 0.02
            weights['system_load'] = weights.get('system_load', 0.0) - 0.015
            changed = True
        elif result in {'stable', 'no_change', 'no_feedback'}:
            weights = self._blend_weights_toward_base(weights, factor=0.15)
            changed = True

        if not changed:
            return

        self.priority_scoring['weights'] = self._normalize_weights(weights)
        self._save_priority_scoring_state()
        feedback['adaptive_weights'] = dict(self.priority_scoring['weights'])

    def _blend_weights_toward_base(self, weights, factor=0.15):
        blended = {}
        base_weights = self.base_priority_scoring.get('weights', {})
        for key, base_value in base_weights.items():
            current_value = float(weights.get(key, base_value))
            blended[key] = current_value + (float(base_value) - current_value) * factor
        return blended

    def _normalize_weights(self, weights):
        bounded = {
            key: max(0.05, min(0.75, float(value)))
            for key, value in weights.items()
        }
        total = sum(bounded.values()) or 1.0
        return {
            key: round(value / total, 4)
            for key, value in bounded.items()
        }

    def _load_priority_scoring_state(self):
        config = json.loads(json.dumps(self.base_priority_scoring))
        try:
            with SCORING_STATE_PATH.open('r', encoding='utf-8') as handle:
                payload = json.load(handle)
            if isinstance(payload, dict) and isinstance(payload.get('weights'), dict):
                merged_weights = dict(config.get('weights', {}))
                for key in merged_weights:
                    merged_weights[key] = float(payload['weights'].get(key, merged_weights[key]))
                config['weights'] = self._normalize_weights(merged_weights)
        except Exception:
            pass
        return config

    def _save_priority_scoring_state(self):
        try:
            with SCORING_STATE_PATH.open('w', encoding='utf-8') as handle:
                json.dump({'weights': self.priority_scoring.get('weights', {})}, handle, indent=2)
        except Exception:
            if self.logger:
                self.logger.log('Failed to save adaptive priority scoring state')

    def _rank_processes(self, processes):
        self._apply_global_ml_ranking(processes)
        ranked = sorted(processes, key=lambda item: float(item['score_details']['score']), reverse=True)
        total = len(ranked)
        for index, item in enumerate(ranked):
            percentile = ((index + 1) / total) if total else 1.0
            item['rank'] = index + 1
            item['rank_percentile'] = round(percentile, 3)
        return ranked

    def _resolve_ranked_priority(self, candidate, total_candidates):
        resolved_base = self._adapt_priority_level(candidate['base_level'])
        score_details = dict(candidate['score_details'])
        rank = int(candidate.get('rank', 1))
        percentile = float(candidate.get('rank_percentile', 1.0))

        if total_candidates <= 1:
            rank_bucket = 'high'
        elif percentile <= 0.34:
            rank_bucket = 'high'
        elif percentile <= 0.67:
            rank_bucket = 'medium'
        else:
            rank_bucket = 'low'

        if rank_bucket == 'high':
            target_level = self._high_priority_level(resolved_base, candidate.get('is_foreground', False))
        elif rank_bucket == 'medium':
            target_level = 'normal'
        else:
            target_level = self._background_priority_level(resolved_base)

        score_details['rank'] = rank
        score_details['rank_percentile'] = percentile
        score_details['rank_bucket'] = rank_bucket
        score_details['bucket'] = rank_bucket
        score_details['base_level'] = candidate['base_level']
        score_details['resolved_base_level'] = resolved_base
        score_details['target_level'] = target_level
        score_details['is_foreground'] = bool(candidate.get('is_foreground', False))
        return target_level, score_details

    def _apply_global_ml_ranking(self, processes):
        if not processes:
            return

        if not all(isinstance(item.get('process'), dict) for item in processes):
            return

        raw_scores = []
        max_cpu = max(float(item['process'].get('cpu', 0.0) or 0.0) for item in processes) or 1.0

        for item in processes:
            score_details = item.get('score_details', {})
            process_name = self._normalize_name(item.get('name'))
            process_scores = self._normalized_ml_process_scores(process_name)
            analysis_scores = self._analysis_intent_scores()
            active_intent = str((self.last_intelligence or {}).get('intent') or '')
            top_intent = max(process_scores, key=process_scores.get) if process_scores else None
            top_probability = float(process_scores.get(top_intent, 0.0)) if top_intent else 0.0
            aligned_probability = float(process_scores.get(active_intent, 0.0)) if active_intent else 0.0
            intent_support = float(analysis_scores.get(top_intent, 0.0)) if top_intent else 0.0
            cpu_ratio = max(0.0, min(1.0, float(item['process'].get('cpu', 0.0) or 0.0) / max_cpu))
            foreground_bonus = 14.0 if item.get('is_foreground') else 0.0

            raw_ml_score = (
                top_probability * 0.38
                + aligned_probability * 0.27
                + intent_support * 0.20
                + cpu_ratio * 100.0 * 0.15
                + foreground_bonus
            )
            raw_scores.append(raw_ml_score)
            score_details['ml_process_intent'] = top_intent or 'Unknown'
            score_details['ml_process_probability'] = round(top_probability, 1)
            score_details['ml_intent_alignment'] = round(aligned_probability, 1)
            score_details['ml_intent_support'] = round(intent_support, 1)
            score_details['ml_cpu_ratio'] = round(cpu_ratio * 100.0, 1)
            score_details['ml_raw_global_score'] = round(raw_ml_score, 1)

        top_raw_score = max(raw_scores) if raw_scores else 0.0
        if top_raw_score <= 0.0:
            return

        for item in processes:
            score_details = item['score_details']
            ml_global_score = min(100.0, max(1.0, (float(score_details['ml_raw_global_score']) / top_raw_score) * 100.0))
            base_score = float(score_details.get('score', 0.0))
            blended_score = base_score * 0.35 + ml_global_score * 0.65
            score_details['ml_global_score'] = round(ml_global_score, 1)
            score_details['base_score'] = round(base_score, 1)
            score_details['score'] = round(blended_score, 1)

    def _resolve_priority_level(self, priority_level, process, system_state, history, is_foreground=False):
        resolved = self._adapt_priority_level(priority_level)
        score_details = self.compute_priority_score(process, system_state, history)
        total_score = float(score_details['score'])
        thresholds = self.priority_scoring.get('thresholds', {})
        high_threshold = float(thresholds.get('high', 65.0))
        medium_threshold = float(thresholds.get('medium', 35.0))

        if is_foreground:
            total_score = min(100.0, total_score + 10.0)

        if total_score >= high_threshold:
            target_level = self._high_priority_level(resolved, is_foreground)
            bucket = 'high'
        elif total_score >= medium_threshold:
            target_level = 'normal'
            bucket = 'medium'
        else:
            target_level = self._background_priority_level(resolved)
            bucket = 'low'

        score_details['score'] = round(total_score, 1)
        score_details['bucket'] = bucket
        score_details['base_level'] = priority_level
        score_details['resolved_base_level'] = resolved
        score_details['target_level'] = target_level
        score_details['is_foreground'] = bool(is_foreground)
        return target_level, score_details

    def _system_load_score(self, system_state):
        cpu_total = max(0.0, min(100.0, float(system_state.get('cpu_total', 0.0) or 0.0)))
        ram_percent = max(0.0, min(100.0, float(system_state.get('ram_percent', 0.0) or 0.0)))
        gpu_percent = max(0.0, min(100.0, float(system_state.get('gpu_percent', 0.0) or 0.0)))
        confidence = max(0.0, min(100.0, float(system_state.get('confidence', 0.0) or 0.0)))
        return min(100.0, max(cpu_total, ram_percent, gpu_percent) * 0.8 + confidence * 0.2)

    def _intent_weight_score(self, process, system_state):
        configured = self.priority_scoring.get('intent_weights', {})
        process_name = self._normalize_name(process.get('name'))
        intent = str(system_state.get('intent', 'Browsing') or 'Browsing')
        confidence = max(0.0, min(100.0, float(system_state.get('confidence', 0.0) or 0.0)))
        ml_alignment_score = self._ml_process_alignment_score(process_name, intent)

        if ml_alignment_score is not None:
            return min(100.0, ml_alignment_score * 0.8 + confidence * 0.2)

        rules = INTENT_RULES.get(intent, INTENT_RULES.get('Browsing', {}))

        for pattern, level in rules.items():
            if re.search(pattern, process_name, re.I):
                base_score = float(configured.get(level, configured.get('normal', 50.0)))
                return min(100.0, base_score * 0.7 + confidence * 0.3)

        return float(configured.get('normal', 50.0))

    def _ml_process_alignment_score(self, process_name, intent):
        if not process_name:
            return None

        normalized_scores = self._normalized_ml_process_scores(process_name)
        if not normalized_scores:
            return None

        top_intent = max(normalized_scores, key=normalized_scores.get)
        top_score = normalized_scores[top_intent]
        ordered_scores = sorted(normalized_scores.values(), reverse=True)
        second_score = ordered_scores[1] if len(ordered_scores) > 1 else 0.0
        margin = max(0.0, top_score - second_score)
        aligned_score = normalized_scores.get(intent)
        if aligned_score is None:
            return None
        if top_score < 25.0 and margin < 5.0:
            return None

        if top_intent == intent:
            return min(100.0, 60.0 + margin * 2.0)
        if top_score >= 45.0:
            return max(5.0, aligned_score * 0.55)
        return aligned_score

    def _normalized_ml_process_scores(self, process_name):
        ml_scores = predict_intent_scores([process_name])
        if not ml_scores:
            return {}

        label_map = {
            'coding': 'Coding',
            'gaming': 'Gaming',
            'meeting': 'Meeting',
            'entertainment': 'Media',
            'productivity': 'Productivity',
            'browsing': 'Browsing',
        }
        return {
            label_map[label]: float(score) * 100.0
            for label, score in ml_scores.items()
            if label in label_map
        }

    def _analysis_intent_scores(self):
        raw_scores = ((self.last_intelligence or {}).get('signals') or {}).get('ml_scores') or {}
        if not isinstance(raw_scores, dict):
            return {}
        return {
            str(intent): max(0.0, min(100.0, float(score)))
            for intent, score in raw_scores.items()
        }

    def _ml_priority_level(self, process_name, intent, confidence, analysis_scores=None):
        alignment_score = self._ml_process_alignment_score(process_name, intent)
        contextual_alignment = self._ml_process_alignment_score(f'{process_name} {intent.lower()}', intent)
        process_scores = self._normalized_ml_process_scores(process_name)
        contextual_scores = self._normalized_ml_process_scores(f'{process_name} {intent.lower()}')
        if contextual_alignment is not None:
            alignment_score = max(alignment_score or 0.0, contextual_alignment)
        elif process_scores:
            process_top_intent = max(process_scores, key=process_scores.get)
            contextual_top_intent = max(contextual_scores, key=contextual_scores.get) if contextual_scores else None
            if process_top_intent == intent or contextual_top_intent == intent:
                alignment_score = max(
                    alignment_score or 0.0,
                    process_scores.get(intent, 0.0),
                    contextual_scores.get(intent, 0.0),
                )
        if alignment_score is None:
            return None

        analysis_scores = analysis_scores or {}
        intent_confidence = max(
            max(0.0, min(100.0, float(confidence or 0.0))),
            float(analysis_scores.get(intent, 0.0)),
        )
        combined_score = alignment_score * 0.7 + intent_confidence * 0.3

        if combined_score >= 78.0:
            return 'high'
        if combined_score >= 62.0:
            return 'above'
        if combined_score >= 42.0:
            return 'normal'
        if combined_score >= 24.0:
            return 'below'
        return 'idle'

    def _history_score(self, process, history):
        entries = [item for item in history[-10:] if isinstance(item, dict)]
        if not entries:
            return 50.0

        configured = self.priority_scoring.get('history_weights', {})
        process_name = self._normalize_name(process.get('name'))
        relevant_scores = []

        for entry in reversed(entries):
            predicted_intent = str(entry.get('effective_intent') or entry.get('predicted_intent') or '').strip()
            summary = str(entry.get('summary', '')).lower()
            matched = not process_name or process_name in summary
            if not matched and predicted_intent:
                matched = process_name.startswith(predicted_intent.lower())

            if matched or not relevant_scores:
                result = str(entry.get('result', 'stable')).strip().lower()
                relevant_scores.append(float(configured.get(result, configured.get('stable', 55.0))))

            if len(relevant_scores) >= 3:
                break

        if not relevant_scores:
            return 50.0
        return sum(relevant_scores) / len(relevant_scores)

    def _high_priority_level(self, level, is_foreground):
        if level in {'high', 'above'}:
            return level
        if is_foreground:
            return 'above'
        return 'high'

    def _background_priority_level(self, level):
        if level in {'below', 'idle'}:
            return self._adapt_priority_level(level)
        background_level = 'below'
        if self.adaptive_aggression >= 2:
            background_level = 'idle'
        return self._adapt_priority_level(background_level)

    def _priority_reason(self, source, base_level, resolved_level, score_details):
        score = score_details.get('score', 0.0)
        bucket = score_details.get('bucket', 'medium')
        if resolved_level == base_level:
            return f"{source} · score={score:.1f} ({bucket})"
        return f"{source} · score={score:.1f} ({bucket}) · adaptive throttle +{self.adaptive_aggression}"

    def _explain_decision(self, candidate, score_details, resolved_level):
        reasons = []
        process_cpu = float(score_details.get("process_cpu", 0.0))
        intent_weight = float(score_details.get("intent_weight", 0.0))
        history_score = float(score_details.get("history_score", 0.0))
        system_load = float(score_details.get("system_load", 0.0))
        ml_global_score = float(score_details.get("ml_global_score", 0.0))
        ml_process_intent = str(score_details.get("ml_process_intent", ""))
        rank_bucket = str(score_details.get("rank_bucket", score_details.get("bucket", "medium")))

        if process_cpu >= 60.0:
            reasons.append("High CPU")
        elif process_cpu <= 15.0:
            reasons.append("Low CPU")

        if ml_global_score >= 75.0:
            if ml_process_intent and ml_process_intent != "Unknown":
                reasons.append(f"Strong ML rank for {ml_process_intent}")
            else:
                reasons.append("Strong ML rank")

        if intent_weight >= 65.0:
            intent_name = str(self.last_intelligence.get("intent") or candidate.get("process", {}).get("intent") or "Matched intent")
            reasons.append(f"{intent_name} intent")

        if history_score >= 60.0:
            reasons.append("Past improvement")
        elif history_score <= 35.0:
            reasons.append("Past regression")

        if system_load >= 65.0:
            reasons.append("High system load")

        if candidate.get("is_foreground"):
            reasons.append("Foreground app")

        reasons.append(f"Top rank" if rank_bucket == "high" else ("Bottom rank" if rank_bucket == "low" else "Mid rank"))
        return " + ".join(reasons) + f" -> {resolved_level}"

    def _shift_priority_level(self, level, steps):
        if level not in PROFILE_PRIORITY_LEVELS or steps == 0:
            return level
        index = PROFILE_PRIORITY_LEVELS.index(level)
        shifted_index = max(0, min(len(PROFILE_PRIORITY_LEVELS) - 1, index + steps))
        return PROFILE_PRIORITY_LEVELS[shifted_index]

    def _normalize_name(self, raw_name):
        return (raw_name or '').strip().lower()

    def _tokenize_active_window(self, title):
        tokens = set()
        cleaned = str(title or '').lower().replace('|', ' ').replace('-', ' ').replace('—', ' ')
        for piece in cleaned.split():
            piece = piece.strip("()[]{}.,:;'\"")
            if len(piece) >= 3:
                tokens.add(piece)
        return tokens

    def _matches_focus_context(self, name, active_window_tokens):
        if not active_window_tokens:
            return False

        process_tokens = self._tokenize_active_window(name)
        normalized_name = self._normalize_name(name)
        if normalized_name in active_window_tokens:
            return True
        return bool(process_tokens & active_window_tokens)

    def _is_protected_process(self, name):
        normalized = self._normalize_name(name)
        if normalized in SYSTEM_PROCESS_NAMES:
            return True
        return any(part in normalized for part in PROTECTED_SUBSTRINGS)

    def _is_safe_target_process(self, pid, process_info):
        name = self._normalize_name(process_info.get('name'))
        if not name or self._is_protected_process(name):
            return False

        status = str(process_info.get('status') or '').lower()
        if status in {'zombie', 'dead', 'stopped'}:
            return False

        username = str(process_info.get('user') or '').strip().lower()
        if username and self.current_user and username != self.current_user:
            return False

        created = process_info.get('create_time')
        if created:
            try:
                if time.time() - float(created) < 15.0:
                    return False
            except (TypeError, ValueError):
                pass

        return True

    def _choose_foreground_pids(self, active_window, processes):
        active_tokens = self._tokenize_active_window(active_window)
        active_pids = set()

        for pid, info in processes.items():
            name = self._normalize_name(info.get('name'))
            if not name or self._is_protected_process(name):
                continue

            stem = name.replace('.exe', '')
            if any(
                stem == token
                or stem.startswith(token + ' ')
                or stem.startswith(token + '(')
                or stem.startswith(token + '-')
                for token in active_tokens
            ):
                active_pids.add(pid)

        return active_pids

    def _should_suspend_for_zero_lag(self, name, effective_intent):
        if self._is_protected_process(name):
            return False

        patterns = []
        if effective_intent == 'Gaming':
            patterns = [
                r'chrome|chromium|firefox|edge|brave|opera|safari',
                r'slack|teams|discord(?!.*overlay)',
                r'spotify|music|vlc|mpv',
                r'onedrive|dropbox|backup|update|torrent',
                r'notion|figma|obsidian|word|excel|powerpoint',
            ]
        elif effective_intent == 'Coding':
            patterns = [
                r'spotify|music|vlc|mpv',
                r'onedrive|dropbox|backup|update|torrent',
                r'steam|riot|epic|battle.net|launcher',
            ]
        elif effective_intent == 'Productivity':
            patterns = [
                r'spotify|music|vlc|mpv',
                r'steam|riot|epic|battle.net|launcher',
                r'torrent|backup|update',
            ]
        elif effective_intent in {'Meeting', 'Media'}:
            patterns = [
                r'steam|valorant|minecraft|fortnite|league|riot',
                r'torrent|backup|update',
                r'spotify|music|vlc|mpv' if effective_intent == 'Meeting' else r'onedrive|dropbox|backup|update',
            ]

        return any(re.search(pattern, name, re.I) for pattern in patterns)

    def _fallback_focus_pids(self, snapshot, processes):
        candidates = []
        for proc in snapshot.get('top_procs', [])[:5]:
            pid = proc.get('pid')
            if pid not in processes:
                continue
            name = self._normalize_name(proc.get('name'))
            if not name or self._is_protected_process(name):
                continue
            candidates.append(pid)
        return set(candidates[:2])

    def _focus_instruction(self, effective_intent, name, active_names):
        active_browser = any(
            re.search(r'chrome|chromium|firefox|edge|brave|opera|safari', active_name, re.I)
            for active_name in active_names
        )

        if re.search(r'zoom|teams|webex|skype', name, re.I):
            return {'level': 'high' if effective_intent == 'Meeting' else 'below', 'ram_limit_mb': None}

        if re.search(r'chrome|chromium|firefox|edge|brave|opera|safari', name, re.I):
            if effective_intent == 'Gaming':
                return {'level': 'idle', 'ram_limit_mb': FOCUS_RAM_LIMITS_MB['browser']}
            if effective_intent == 'Meeting':
                return {'level': 'below', 'ram_limit_mb': FOCUS_RAM_LIMITS_MB['browser']}
            return {
                'level': 'below' if active_browser else 'idle',
                'ram_limit_mb': FOCUS_RAM_LIMITS_MB['browser'],
            }

        if re.search(r'discord|slack', name, re.I):
            return {
                'level': 'normal' if effective_intent == 'Meeting' else 'below',
                'ram_limit_mb': FOCUS_RAM_LIMITS_MB['communication'],
            }

        if re.search(r'spotify|music|vlc|mpv|iina', name, re.I):
            return {'level': 'idle', 'ram_limit_mb': FOCUS_RAM_LIMITS_MB['media']}

        if re.search(r'steam|riot|epic|battle.net|launcher', name, re.I):
            return {
                'level': 'below' if effective_intent == 'Gaming' else 'idle',
                'ram_limit_mb': FOCUS_RAM_LIMITS_MB['launcher'],
            }

        if re.search(r'onedrive|dropbox|backup|update|torrent', name, re.I):
            return {'level': 'idle', 'ram_limit_mb': None}

        return None

    def _apply_focus_mode(self, snapshot, effective_intent, processes, workload_profile=None, max_actions=None, stability_assessment=None):
        if not self.focus_mode_enabled:
            return []

        focus_target = str((workload_profile or {}).get('focus_target_app', '')).strip()
        active_pids = self._choose_foreground_pids(snapshot.get('active_window', ''), processes)
        if focus_target:
            active_pids |= self._match_profile_target_pids(focus_target, processes)
        if not active_pids:
            active_pids = self._fallback_focus_pids(snapshot, processes)

        active_names = {
            self._normalize_name(processes[pid].get('name'))
            for pid in active_pids
            if pid in processes
        }
        actions = []
        remaining = max_actions if max_actions is not None else 999

        for pid in active_pids:
            if remaining <= 0:
                break
            info = processes.get(pid) or {}
            name = self._normalize_name(info.get('name'))
            if not name or self._is_protected_process(name):
                continue
            current_nice = info.get('nice', 0)
            boost_level = 'high' if effective_intent in {'Meeting', 'Gaming', 'Coding'} else 'above'
            action = self._set_priority(
                pid,
                name,
                boost_level,
                current_nice,
                reason=f'focus mode: active {effective_intent.lower()} app',
            )
            if action:
                actions.append(action)
                remaining -= 1

        for pid, info in processes.items():
            if remaining <= 0:
                break
            if pid in active_pids:
                continue

            name = self._normalize_name(info.get('name'))
            if not name or self._is_protected_process(name) or not self._is_safe_target_process(pid, info):
                continue

            instruction = self._focus_instruction(effective_intent, name, active_names)
            if not instruction:
                continue

            action = self._set_priority(
                pid,
                name,
                instruction['level'],
                info.get('nice', 0),
                reason=f'focus mode: background throttle for {effective_intent.lower()}',
            )
            if action:
                actions.append(action)
                remaining -= 1
                if remaining <= 0:
                    break

            cpu_action = self._set_cpu_limit(
                pid,
                name,
                instruction['level'],
                reason=f'focus mode: background throttle for {effective_intent.lower()}',
            )
            if cpu_action:
                actions.append(cpu_action)
                remaining -= 1
                if remaining <= 0:
                    break

            ram_limit_mb = instruction.get('ram_limit_mb')
            if ram_limit_mb and self.platform in {'Linux', 'Darwin', 'Windows'}:
                ram_action = self._set_ram_limit_action(
                    pid,
                    name,
                    ram_limit_mb,
                    reason=f'focus mode: memory limit for {effective_intent.lower()}',
                )
                if ram_action:
                    actions.append(ram_action)
                    remaining -= 1

        return actions

    def _apply_zero_lag(self, snapshot, effective_intent, processes, workload_profile=None, max_actions=None, stability_assessment=None):
        if not self.zero_lag_enabled:
            return self._resume_zero_lag_processes(reason='zero-lag disabled')

        stability = stability_assessment or {}
        if not stability.get('allow_zero_lag_suspend', True):
            return self._resume_zero_lag_processes(reason='stability guard: zero-lag paused')

        focus_target = str((workload_profile or {}).get('focus_target_app', '')).strip()
        active_pids = self._choose_foreground_pids(snapshot.get('active_window', ''), processes)
        if focus_target:
            active_pids |= self._match_profile_target_pids(focus_target, processes)
        actions = []
        desired_suspended = set()
        remaining_suspends = min(
            int(stability.get('max_zero_lag_suspends', MAX_ZERO_LAG_SUSPENDS_BY_RISK['low'])),
            max_actions if max_actions is not None else MAX_ZERO_LAG_SUSPENDS_BY_RISK['low'],
        )

        for pid, info in processes.items():
            if remaining_suspends <= 0:
                break
            name = self._normalize_name(info.get('name'))
            if not name or pid in active_pids:
                continue
            if not self._is_safe_target_process(pid, info):
                continue
            if not self._should_suspend_for_zero_lag(name, effective_intent):
                continue
            desired_suspended.add(pid)
            if self.platform == 'Windows':
                action = {
                    'type': 'suspend',
                    'pid': pid,
                    'name': name,
                    'requested_level': 'simulate_pause',
                    'from_priority': 'running',
                    'to_priority': 'simulated_pause',
                    'reason': f'zero-lag simulated pause: {effective_intent}',
                    'platform': self.platform,
                    'status': 'dry_run',
                    'message': f"[SIMULATED] Would pause {name} (pid:{pid}) for zero-lag {effective_intent.lower()} mode",
                }
            else:
                action = self._suspend_process(pid, name, reason=f'zero-lag: {effective_intent}')
            if action:
                actions.append(action)
                remaining_suspends -= 1

        for pid in list(self.suspended_processes):
            if pid not in desired_suspended:
                action = self._resume_process(pid, reason=f'zero-lag refresh: {effective_intent}')
                if action:
                    actions.append(action)

        return actions

    def _suspend_process(self, pid, name, reason=None):
        suffix = f" [{reason}]" if reason else ""
        base = {
            'type': 'suspend',
            'pid': pid,
            'name': name,
            'requested_level': 'suspend',
            'from_priority': 'running',
            'to_priority': 'stopped',
            'reason': reason or 'zero-lag',
            'platform': self.platform,
        }

        if pid in self.suspended_processes:
            return None

        if self.dry_run:
            return {**base, 'status': 'dry_run', 'message': f"[DRY-RUN] Would suspend {name}(pid:{pid}){suffix}"}

        try:
            proc = psutil.Process(pid)
            proc.suspend()
            self.suspended_processes[pid] = name
            return {**base, 'status': 'applied', 'message': f"⏸ {name} (pid:{pid}) suspended{suffix}"}
        except psutil.AccessDenied:
            return {**base, 'status': 'warning', 'message': f"⚠️  Could not suspend {name} (pid:{pid}): admin required{suffix}"}
        except psutil.NoSuchProcess:
            return None
        except Exception as exc:
            return {**base, 'status': 'warning', 'message': f"⚠️  Could not suspend {name} (pid:{pid}): {exc}{suffix}"}

    def _resume_process(self, pid, reason=None):
        name = self.suspended_processes.get(pid, f'pid:{pid}')
        suffix = f" [{reason}]" if reason else ""
        base = {
            'type': 'resume',
            'pid': pid,
            'name': name,
            'requested_level': 'resume',
            'from_priority': 'stopped',
            'to_priority': 'running',
            'reason': reason or 'zero-lag',
            'platform': self.platform,
        }

        if self.dry_run:
            self.suspended_processes.pop(pid, None)
            return {**base, 'status': 'dry_run', 'message': f"[DRY-RUN] Would resume {name}(pid:{pid}){suffix}"}

        try:
            proc = psutil.Process(pid)
            proc.resume()
            self.suspended_processes.pop(pid, None)
            return {**base, 'status': 'applied', 'message': f"▶ {name} (pid:{pid}) resumed{suffix}"}
        except psutil.NoSuchProcess:
            self.suspended_processes.pop(pid, None)
            return None
        except psutil.AccessDenied:
            return {**base, 'status': 'warning', 'message': f"⚠️  Could not resume {name} (pid:{pid}): admin required{suffix}"}
        except Exception as exc:
            return {**base, 'status': 'warning', 'message': f"⚠️  Could not resume {name} (pid:{pid}): {exc}{suffix}"}

    def _resume_zero_lag_processes(self, reason='zero-lag disabled'):
        actions = []
        for pid in list(self.suspended_processes):
            action = self._resume_process(pid, reason=reason)
            if action:
                actions.append(action)
        return actions

    # ─── CPU PRIORITY ─────────────────────────────────────────────────────────

    def _set_priority(self, pid, name, level, current_nice, reason=None):
        """
        Actually change the CPU scheduling priority of a process.
        Linux/macOS: os.nice() or renice subprocess
        Windows: SetPriorityClass via win32process
        """
        try:
            p = psutil.Process(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

        if self.platform == 'Windows':
            return self._set_priority_windows(pid, name, level, p, reason=reason)
        else:
            return self._set_priority_unix(pid, name, level, current_nice, p, reason=reason)

    def _run_taskpolicy(self, argv: list[str]) -> bool:
        exe = "/usr/bin/taskpolicy"
        if self.platform != "Darwin" or self.dry_run or not os.path.isfile(exe):
            return False
        try:
            result = subprocess.run(
                [exe, *argv],
                check=False,
                capture_output=True,
                timeout=8,
            )
            return result.returncode == 0
        except Exception:
            return False

    def _darwin_apply_scheduling_policy(self, pid: int, level: str) -> str:
        """macOS: taskpolicy -b / -B / QoS clamp for real background throttling (requires appropriate privileges)."""
        if self.platform != "Darwin" or self.dry_run:
            return ""
        exe = "/usr/bin/taskpolicy"
        if not os.path.isfile(exe):
            return ""
        notes: list[str] = []
        try:
            if level in ("high", "above", "normal"):
                if self._run_taskpolicy(["-B", "-p", str(pid)]):
                    notes.append("taskpolicy=fg")
                    self._darwin_bg_pids.discard(pid)
            elif level in ("below", "idle"):
                if self._run_taskpolicy(["-b", "-p", str(pid)]):
                    notes.append("taskpolicy=bg")
                    self._darwin_bg_pids.add(pid)
                if level == "idle":
                    if self._run_taskpolicy(["-c", "background", "-p", str(pid)]):
                        notes.append("qos=background")
        except Exception:
            return ""
        if not notes:
            return ""
        return " · " + ",".join(notes)

    def _set_priority_unix(self, pid, name, level, current_nice, proc, reason=None):
        target_nice = PRIORITY_MAP[level]
        suffix = f" [{reason}]" if reason else ""
        base = {
            "type": "priority",
            "pid": pid,
            "name": name,
            "requested_level": level,
            "from_priority": str(current_nice),
            "to_priority": str(target_nice),
            "reason": reason or "intent rule",
            "platform": self.platform,
        }

        # 1. Capture BEFORE value
        try:
            before = proc.nice()
        except Exception:
            before = current_nice

        # 2. Skip if already at target
        if before == target_nice:
            return None

        # 3. Save original if first time we touch this process
        if pid not in self.original_priorities:
            self.original_priorities[pid] = before

        if self.dry_run:
            darwin_hint = " + taskpolicy(bg/fg)" if self.platform == "Darwin" else ""
            message = f"[DRY-RUN] Would renice {name}(pid:{pid}) → nice={target_nice} ({level}){darwin_hint}{suffix}"
            return {**base, "status": "dry_run", "message": message}

        status = "applied"
        error_msg = ""
        
        # 4. Attempt application
        try:
            # Try Method 1: psutil
            proc.nice(target_nice)
        except psutil.AccessDenied:
            try:
                # Try Method 2: renice command
                subprocess.run(
                    ['renice', '-n', str(target_nice), '-p', str(pid)],
                    check=True, capture_output=True, timeout=5
                )
            except Exception as e:
                status = "warning"
                error_msg = str(e)
        except Exception as e:
            status = "warning"
            error_msg = str(e)

        # 5. VERIFY by re-fetching from OS
        try:
            after = proc.nice()
        except Exception:
            after = before # Process might have exited

        # Update status based on real OS state
        if after != before:
            status = "applied"
            # Log success
            log_msg = f"PID {pid}: priority changed from {before} → {after}"
            print(log_msg)
            if self.logger:
                self.logger.log(log_msg)
        elif status != "warning":
            status = "no_change"

        direction = '🔼' if target_nice < before else ('🔽' if target_nice > before else '↔️')
        
        if status == "applied":
            policy = self._darwin_apply_scheduling_policy(pid, level)
            message = f"{direction} {name} (pid:{pid}) priority → {level} (nice={after}){policy}{suffix}"
        elif status == "no_change":
            # If target < before, it's a boost that likely failed due to root
            perm_hint = " (requires sudo for boosts)" if target_nice < before else ""
            message = f"ℹ️  {name} (pid:{pid}) priority stayed at {before}{perm_hint}{suffix}"
        else:
            message = f"⚠️  Failure for {name} (pid:{pid}): {error_msg}{suffix}"

        return {**base, "status": status, "message": message, "from_priority": str(before), "to_priority": str(after)}

    def _set_cpu_limit_windows(self, pid, name, quota_percent, base_info, suffix):
        if not WIN32_AVAILABLE:
            return {**base_info, "status": "warning", "message": f"⚠️ win32job not available{suffix}"}

        try:
            # Normalize quota: win32job CpuRate is 1/100 of a percent (0-10000)
            # but wait, standard Win32 CpuRate is actually 100 * percent. 
            # e.g. 20% = 2000.
            cpu_rate = int(quota_percent * 100)

            if pid in self.windows_jobs:
                hJob = self.windows_jobs[pid]['hJob']
            else:
                # Use a specific name for the job object to allow potential re-attachment or debugging
                job_name = f"NeuroSched_CPU_{pid}"
                hJob = win32job.CreateJobObject(None, job_name)
                hProc = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
                try:
                    win32job.AssignProcessToJobObject(hJob, hProc)
                except Exception as exc:
                    # Often fails if already in a job; on Win8+ this is usually okay if JOB_OBJECT_LIMIT_BREAKAWAY_OK is set
                    # but for basic capping we just report the error.
                    if "already part of a job" in str(exc).lower():
                        return {**base_info, "status": "warning", "message": f"⚠️ {name} already in another Job Object (Windows limiting failed){suffix}"}
                    raise exc
                self.windows_jobs[pid] = {'hJob': hJob, 'hProc': hProc, 'cpu': quota_percent}

            limit_info = win32job.QueryInformationJobObject(hJob, win32job.JobObjectCpuRateControlInformation)
            limit_info['ControlFlags'] = win32job.JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | win32job.JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP
            limit_info['CpuRate'] = cpu_rate
            win32job.SetInformationJobObject(hJob, win32job.JobObjectCpuRateControlInformation, limit_info)
            
            return {**base_info, "status": "applied", "message": f"🧮 {name} (pid:{pid}) CPU capped (Job) → {quota_percent}%{suffix}"}
        except Exception as e:
            return {**base_info, "status": "warning", "message": f"⚠️ Windows Job CPU cap failed: {e}{suffix}"}

    def _set_cpu_limit_darwin(self, pid, name, quota_percent, base_info, suffix):
        exe = "/usr/bin/taskpolicy"
        if not os.path.isfile(exe):
            return None
        try:
            subprocess.run([exe, "-c", "background", "-p", str(pid)], check=False, capture_output=True, timeout=8)
            subprocess.run([exe, "-b", "-p", str(pid)], check=False, capture_output=True, timeout=8)
            return {**base_info, "status": "applied", "message": f"🧮 {name} (pid:{pid}) CPU throttled (taskpolicy){suffix}"}
        except Exception as e:
            return {**base_info, "status": "warning", "message": f"⚠️ macOS CPU cap failed for {name}: {e}{suffix}"}

    def _set_cpu_limit(self, pid, name, level, reason=None):
        quota_percent = CPU_LIMIT_BY_LEVEL.get(level)
        if not quota_percent:
            return None

        suffix = f" [{reason}]" if reason else ""
        base = {
            "type": "cpu_limit",
            "pid": pid,
            "name": name,
            "requested_level": f"cpu {quota_percent}%",
            "from_priority": "unbounded",
            "to_priority": f"{quota_percent}%",
            "reason": reason or "intent rule",
            "platform": self.platform,
        }

        if self.dry_run:
            message = f"[DRY-RUN] Would cap CPU for {name}(pid:{pid}) → {quota_percent}%{suffix}"
            return {**base, "status": "dry_run", "message": message}

        if self.platform == 'Windows':
            return self._set_cpu_limit_windows(pid, name, quota_percent, base, suffix)
        elif self.platform == 'Darwin':
            return self._set_cpu_limit_darwin(pid, name, quota_percent, base, suffix)

        cgroup_name = f"neurosched_cpu_{pid}"
        try:
            # 1. Try Cgroup v2 (Unified)
            v2_root = "/sys/fs/cgroup"
            v2_path = os.path.join(v2_root, cgroup_name)
            if os.path.exists(os.path.join(v2_root, "cgroup.controllers")):
                os.makedirs(v2_path, exist_ok=True)
                period_us = 100000
                quota_us = max(1000, int(period_us * (quota_percent / 100.0)))
                with open(os.path.join(v2_path, "cpu.max"), "w") as h:
                    h.write(f"{quota_us} {period_us}")
                with open(os.path.join(v2_path, "cgroup.procs"), "w") as h:
                    h.write(str(pid))
                self._cpu_cgroup_created.add(cgroup_name)
                return {**base, "status": "applied", "message": f"🧮 {name} (pid:{pid}) CPU capped (v2) → {quota_percent}%{suffix}"}

            # 2. Try Cgroup v1 (Legacy)
            v1_path = f"/sys/fs/cgroup/cpu/{cgroup_name}"
            os.makedirs(v1_path, exist_ok=True)
            period_us = 100000
            quota_us = max(1000, int(period_us * (quota_percent / 100.0)))
            with open(f"{v1_path}/cpu.cfs_period_us", "w") as h:
                h.write(str(period_us))
            with open(f"{v1_path}/cpu.cfs_quota_us", "w") as h:
                h.write(str(quota_us))
            with open(f"{v1_path}/tasks", "w") as h:
                h.write(str(pid))
            self._cpu_cgroup_created.add(cgroup_name)
            return {**base, "status": "applied", "message": f"🧮 {name} (pid:{pid}) CPU capped (v1) → {quota_percent}%{suffix}"}

        except PermissionError:
            return {**base, "status": "warning", "message": f"⚠️ Linux CPU cap needs root/sudo: {name}{suffix}"}
        except (IOError, OSError) as exc:
            return {**base, "status": "warning", "message": f"⚠️ Linux CPU cap failed for {name}: {exc}{suffix}"}

    def _set_priority_windows(self, pid, name, level, proc, reason=None):
        base = {
            "type": "priority",
            "pid": pid,
            "name": name,
            "requested_level": level,
            "from_priority": "unknown",
            "to_priority": level,
            "reason": reason or "intent rule",
            "platform": self.platform,
        }
        if not WIN32_AVAILABLE:
            if self.dry_run:
                message = f"[DRY-RUN] Would set {name}(pid:{pid}) → {level}" + (f" [{reason}]" if reason else "")
                return {**base, "status": "dry_run", "message": message}
            message = "⚠️  pywin32 not installed. Run: pip install pywin32"
            return {**base, "status": "warning", "message": message}

        target_class = PRIORITY_MAP[level]
        suffix = f" [{reason}]" if reason else ""

        # 1. Capture BEFORE value
        try:
            # Re-fetch priority class to be accurate
            # We can use proc.nice() as psutil handles Windows priority classes too
            before_val = proc.nice()
            # Map psutil constant back to string if possible, or just keep as is
            before = str(before_val)
        except Exception:
            before = "unknown"

        if self.dry_run:
            aff = " + affinity(last CPU)" if level in ("below", "idle") else ""
            message = f"[DRY-RUN] Would SetPriorityClass {name}(pid:{pid}) → {level}{aff}{suffix}"
            return {**base, "status": "dry_run", "message": message}

        status = "applied"
        error_msg = ""

        try:
            handle = win32api.OpenProcess(
                win32con.PROCESS_ALL_ACCESS, False, pid
            )
            try:
                _proc_mask, sys_mask = win32process.GetProcessAffinityMask(handle)
                if pid not in self.original_affinities:
                    self.original_affinities[pid] = int(sys_mask)
                ncpu = int(psutil.cpu_count() or 1)
                if level in ("below", "idle"):
                    bg_mask = 1 << (ncpu - 1) if ncpu > 1 else 1
                    win32process.SetProcessAffinityMask(handle, bg_mask)
                else:
                    win32process.SetProcessAffinityMask(handle, self.original_affinities[pid])
            except Exception:
                pass

            win32process.SetPriorityClass(handle, target_class)
            win32api.CloseHandle(handle)

            if pid not in self.original_priorities:
                self.original_priorities[pid] = win32con.NORMAL_PRIORITY_CLASS

        except Exception as e:
            status = "warning"
            error_msg = str(e)

        # 2. VERIFY by re-fetching from OS
        try:
            after_val = proc.nice()
            after = str(after_val)
        except Exception:
            after = before

        # Update status based on real OS state
        if after != before:
            status = "applied"
            # Log success
            log_msg = f"PID {pid}: priority changed from {before} → {after}"
            print(log_msg)
            if self.logger:
                self.logger.log(log_msg)
        elif status != "warning":
            status = "no_change"

        direction = '🔼' if level in ('high', 'above') else '🔽'
        aff_note = " · affinity=throttle" if level in ("below", "idle") else ""
        
        if status == "applied":
            message = f"{direction} {name} (pid:{pid}) priority → {level}{aff_note}{suffix}"
        elif status == "no_change":
            perm_hint = " (Admin privileges may be required for some calls)" if level in ('high', 'above') else ""
            message = f"ℹ️  {name} (pid:{pid}) priority stayed at {before}{perm_hint}{suffix}"
        else:
            message = f"⚠️  Failure for {name} (pid:{pid}): {error_msg}{suffix}"

        return {**base, "status": status, "message": message, "from_priority": before, "to_priority": after}

    # ─── RAM LIMIT (Linux cgroups) ────────────────────────────────────────────

    def _set_ram_limit_darwin(self, pid, name, limit_mb):
        """Best-effort per-process soft cap via taskpolicy -m (macOS; may not apply to all PIDs)."""
        exe = "/usr/bin/taskpolicy"
        if not os.path.isfile(exe):
            return f"⚠️  {name}: taskpolicy not found — install macOS command-line tools"
        try:
            result = subprocess.run(
                [exe, "-m", str(int(limit_mb)), "-p", str(pid)],
                check=False,
                capture_output=True,
                text=True,
                timeout=8,
            )
            if result.returncode == 0:
                return f"🧠 {name} (pid:{pid}) RAM soft-cap (taskpolicy) → {limit_mb}MB"
            detail = (result.stderr or result.stdout or "").strip()
            return f"⚠️  macOS RAM cap not applied to {name}: {detail or 'taskpolicy rejected'}"
        except Exception as exc:
            return f"⚠️  macOS RAM cap failed for {name}: {exc}"

    def _set_ram_limit_windows(self, pid, name, limit_mb):
        if not WIN32_AVAILABLE:
            return f"⚠️ Windows RAM cap failed: win32job not available for {name}"
        try:
            if pid in self.windows_jobs:
                hJob = self.windows_jobs[pid]['hJob']
            else:
                job_name = f"NeuroSched_RAM_{pid}"
                hJob = win32job.CreateJobObject(None, job_name)
                hProc = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
                try:
                    win32job.AssignProcessToJobObject(hJob, hProc)
                except Exception as exc:
                    if "already part of a job" in str(exc).lower():
                        return f"⚠️ {name} already in another Job Object (Windows limiting failed)"
                    raise exc
                self.windows_jobs[pid] = {'hJob': hJob, 'hProc': hProc}

            limit_info = win32job.QueryInformationJobObject(hJob, win32job.JobObjectExtendedLimitInformation)
            limit_info['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
            limit_info['ProcessMemoryLimit'] = int(limit_mb * 1024 * 1024)
            win32job.SetInformationJobObject(hJob, win32job.JobObjectExtendedLimitInformation, limit_info)
            self.windows_jobs[pid]['ram'] = limit_mb
            return f"🧠 {name} (pid:{pid}) RAM capped (Job) → {limit_mb}MB"
        except Exception as e:
            return f"⚠️ Windows Job RAM cap failed for {name}: {e}"

    def _set_ram_limit(self, pid, name, limit_mb):
        """
        Linux: cgroups memory.max / limit_in_bytes.
        macOS: taskpolicy -m when the system allows it for live PIDs (often requires root).
        Windows: JobObject extended memory limits.
        """
        if self.dry_run:
            return f"[DRY-RUN] Would limit {name}(pid:{pid}) RAM → {limit_mb}MB"

        if self.platform == "Darwin":
            return self._set_ram_limit_darwin(pid, name, limit_mb)
        elif self.platform == "Windows":
            return self._set_ram_limit_windows(pid, name, limit_mb)

        cgroup_name = f"neurosched_ram_{pid}"
        try:
            # 1. Try Cgroup v2 (Unified)
            v2_root = "/sys/fs/cgroup"
            v2_path = os.path.join(v2_root, cgroup_name)
            if os.path.exists(os.path.join(v2_root, "cgroup.controllers")):
                os.makedirs(v2_path, exist_ok=True)
                limit_bytes = int(limit_mb * 1024 * 1024)
                with open(os.path.join(v2_path, "memory.max"), "w") as h:
                    h.write(str(limit_bytes))
                with open(os.path.join(v2_path, "cgroup.procs"), "w") as h:
                    h.write(str(pid))
                self._cgroup_created.add(cgroup_name)
                return f"🧠 {name} (pid:{pid}) RAM capped (v2) → {limit_mb}MB"

            # 2. Try Cgroup v1 (Legacy)
            v1_path = f"/sys/fs/cgroup/memory/{cgroup_name}"
            os.makedirs(v1_path, exist_ok=True)
            limit_bytes = int(limit_mb * 1024 * 1024)
            with open(f"{v1_path}/memory.limit_in_bytes", "w") as h:
                h.write(str(limit_bytes))
            with open(f"{v1_path}/tasks", "w") as h:
                h.write(str(pid))
            self._cgroup_created.add(cgroup_name)
            return f"🧠 {name} (pid:{pid}) RAM capped (v1) → {limit_mb}MB"

        except PermissionError:
            return f"⚠️ Linux RAM cap needs root/sudo: {name}"
        except (IOError, OSError) as exc:
            return f"⚠️ Linux RAM cap failed for {name}: {exc}"

    def _set_ram_limit_action(self, pid, name, limit_mb, reason=None):
        base = {
            "type": "memory",
            "pid": pid,
            "name": name,
            "requested_level": "ram limit",
            "from_priority": "unbounded",
            "to_priority": f"{limit_mb}MB",
            "target_limit_mb": limit_mb,
            "reason": reason or "intent rule",
            "platform": self.platform,
        }
        message = self._set_ram_limit(pid, name, limit_mb)
        if not message:
            return None

        if message.startswith("[DRY-RUN]"):
            status = "dry_run"
        elif message.startswith("⚠️"):
            status = "warning"
        else:
            status = "applied"

        return {**base, "status": status, "message": message}

    def _set_ram_limit_cgroupv2(self, pid, name, limit_mb, cgroup_name):
        """cgroups v2 fallback (modern Linux kernels)."""
        cgroup_path = f"/sys/fs/cgroup/{cgroup_name}"
        try:
            os.makedirs(cgroup_path, exist_ok=True)
            limit_bytes = limit_mb * 1024 * 1024
            with open(f"{cgroup_path}/memory.max", 'w') as f:
                f.write(str(limit_bytes))
            with open(f"{cgroup_path}/cgroup.procs", 'w') as f:
                f.write(str(pid))
            return f"🧠 {name} (pid:{pid}) RAM capped (v2) → {limit_mb}MB"
        except Exception as e:
            return f"⚠️  cgroupv2 error for {name}: {e}"

    # ─── RESTORE ──────────────────────────────────────────────────────────────

    def restore_all(self, verbose=True):
        """
        Restore all modified processes back to their original priorities.
        Called on shutdown.
        """
        if verbose:
            print("\n🔄 Restoring original process priorities...")
        restored = 0

        if self.platform == "Darwin":
            exe = "/usr/bin/taskpolicy"
            for bg_pid in list(self._darwin_bg_pids):
                try:
                    if os.path.isfile(exe):
                        subprocess.run(
                            [exe, "-B", "-p", str(bg_pid)],
                            check=False,
                            capture_output=True,
                            timeout=5,
                        )
                except Exception:
                    pass
            self._darwin_bg_pids.clear()

        if self.platform == "Windows" and WIN32_AVAILABLE:
            for pid, aff_mask in list(self.original_affinities.items()):
                try:
                    handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
                    win32process.SetProcessAffinityMask(handle, aff_mask)
                    win32api.CloseHandle(handle)
                except Exception:
                    pass
            self.original_affinities.clear()

            for pid, job_info in list(self.windows_jobs.items()):
                try:
                    win32api.CloseHandle(job_info['hJob'])
                except Exception:
                    pass
            self.windows_jobs.clear()

        for pid, original in self.original_priorities.items():
            try:
                p = psutil.Process(pid)
                if self.platform == 'Windows' and WIN32_AVAILABLE:
                    handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
                    win32process.SetPriorityClass(handle, original)
                    win32api.CloseHandle(handle)
                else:
                    p.nice(original)
                restored += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied, Exception):
                pass

        for pid in list(self.suspended_processes):
            try:
                proc = psutil.Process(pid)
                proc.resume()
            except Exception:
                pass
            finally:
                self.suspended_processes.pop(pid, None)

        # Clean up cgroups (Linux)
        if self.platform == 'Linux':
            for cgroup_name in self._cgroup_created:
                for base in ['/sys/fs/cgroup/memory', '/sys/fs/cgroup']:
                    path = f"{base}/{cgroup_name}"
                    try:
                        # Move PID out before removing
                        with open(f"{path}/tasks", 'r') as f:
                            pids = f.read().strip().split()
                        for p in pids:
                            with open('/sys/fs/cgroup/memory/tasks', 'w') as f:
                                f.write(p)
                        os.rmdir(path)
                        break
                    except Exception:
                        pass
            for cgroup_name in self._cpu_cgroup_created:
                for base in ['/sys/fs/cgroup/cpu', '/sys/fs/cgroup']:
                    path = f"{base}/{cgroup_name}"
                    try:
                        os.rmdir(path)
                        break
                    except Exception:
                        pass

        if verbose:
            print(f"   ✅ Restored {restored} processes.")
