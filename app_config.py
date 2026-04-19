from __future__ import annotations

import json
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
APP_CONFIG_PATH = BASE_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "gaming": {"priority": "high"},
    "coding": {"priority": "medium"},
    "entertainment": {"priority": "low"},
    "priority_scoring": {
        "weights": {
            "process_cpu": 0.45,
            "intent_weight": 0.25,
            "history_score": 0.15,
            "system_load": 0.15,
        },
        "thresholds": {
            "high": 65.0,
            "medium": 35.0,
        },
        "intent_weights": {
            "high": 90.0,
            "above": 75.0,
            "normal": 50.0,
            "below": 25.0,
            "idle": 10.0,
        },
        "history_weights": {
            "improved": 80.0,
            "stable": 55.0,
            "no_change": 50.0,
            "no_feedback": 45.0,
            "regressed": 20.0,
        },
    },
}

INTENT_CONFIG_ALIASES = {
    "gaming": "Gaming",
    "coding": "Coding",
    "entertainment": "Media",
    "media": "Media",
    "meeting": "Meeting",
    "productivity": "Productivity",
    "browsing": "Browsing",
}


def load_app_config() -> dict[str, Any]:
    try:
        with APP_CONFIG_PATH.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, dict):
            return payload
    except Exception:
        pass
    return dict(DEFAULT_CONFIG)


def load_intent_priority_config() -> dict[str, str]:
    payload = load_app_config()
    resolved: dict[str, str] = {}

    for raw_key, settings in payload.items():
        intent_name = INTENT_CONFIG_ALIASES.get(str(raw_key).strip().lower())
        if not intent_name or not isinstance(settings, dict):
            continue

        priority = str(settings.get("priority", "")).strip().lower()
        if priority in {"high", "medium", "low"}:
            resolved[intent_name] = priority

    return resolved


def load_priority_scoring_config() -> dict[str, Any]:
    payload = load_app_config()
    scoring = payload.get("priority_scoring")
    if not isinstance(scoring, dict):
        scoring = {}

    default_scoring = DEFAULT_CONFIG["priority_scoring"]
    weights = dict(default_scoring["weights"])
    thresholds = dict(default_scoring["thresholds"])
    intent_weights = dict(default_scoring["intent_weights"])
    history_weights = dict(default_scoring["history_weights"])

    raw_weights = scoring.get("weights")
    if isinstance(raw_weights, dict):
        for key in weights:
            try:
                weights[key] = float(raw_weights.get(key, weights[key]))
            except (TypeError, ValueError):
                pass

    raw_thresholds = scoring.get("thresholds")
    if isinstance(raw_thresholds, dict):
        for key in thresholds:
            try:
                thresholds[key] = float(raw_thresholds.get(key, thresholds[key]))
            except (TypeError, ValueError):
                pass

    raw_intent_weights = scoring.get("intent_weights")
    if isinstance(raw_intent_weights, dict):
        for key in intent_weights:
            try:
                intent_weights[key] = float(raw_intent_weights.get(key, intent_weights[key]))
            except (TypeError, ValueError):
                pass

    raw_history_weights = scoring.get("history_weights")
    if isinstance(raw_history_weights, dict):
        for key in history_weights:
            try:
                history_weights[key] = float(raw_history_weights.get(key, history_weights[key]))
            except (TypeError, ValueError):
                pass

    return {
        "weights": weights,
        "thresholds": thresholds,
        "intent_weights": intent_weights,
        "history_weights": history_weights,
    }
