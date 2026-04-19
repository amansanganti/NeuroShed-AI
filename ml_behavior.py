"""
Learned intent from time-of-day, CPU/load, and coarse app-usage signals.

Trains a gradient-boosted classifier on dense features so the scheduler can
infer e.g. evening + game launchers -> gaming, weekday morning -> work/coding,
once enough feedback history exists. Bootstraps from synthetic routine priors.
"""

from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta
from threading import RLock
from typing import Any

from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.pipeline import Pipeline

from ml_intent import INTENT_LABELS, _normalize_intent_label

# Keyword masses per coarse category (aligned with model labels, not display INTENTS)
TOKEN_SIGNALS: dict[str, frozenset[str]] = {
    "gaming": frozenset(
        "steam valorant riot epic fortnite minecraft game fps launcher "
        "battlenet overwatch apex genshin discord overlay nvidia".split()
    ),
    "coding": frozenset(
        "code python node git docker terminal vscode cursor pycharm intellij "
        "npm webpack vite kubernetes makefile rust cargo".split()
    ),
    "meeting": frozenset(
        "zoom teams meet webex skype slack call calendar presentation microphone".split()
    ),
    "entertainment": frozenset(
        "youtube netflix spotify vlc music stream twitch podcast hulu prime video".split()
    ),
    "productivity": frozenset(
        "notion figma trello jira word excel powerpoint obsidian docs sheets".split()
    ),
    "browsing": frozenset(
        "chrome safari firefox edge browser reddit wikipedia amazon search".split()
    ),
}

MIN_HISTORY_ROWS = 5
MIN_HISTORY_LABELS = 3
MAX_HISTORY_LABEL_DOMINANCE = 0.7


def _token_mass(counts: Counter[str], keywords: frozenset[str]) -> float:
    return float(sum(counts[tok] * 3.0 for tok in keywords if tok in counts))


def build_behavior_features(snapshot: dict[str, Any], counts: Counter[str]) -> dict[str, float]:
    ts_raw = snapshot.get("timestamp")
    try:
        ts = float(ts_raw) if ts_raw is not None else time.time()
    except (TypeError, ValueError):
        ts = time.time()
    dt = datetime.fromtimestamp(ts)
    hour = dt.hour + dt.minute / 60.0
    dow = float(dt.weekday())

    all_procs = snapshot.get("all_procs") or {}
    top_procs = snapshot.get("top_procs") or []
    cpus = [float(p.get("cpu") or 0.0) for p in top_procs[:6]]

    feats: dict[str, float] = {
        "hour_sin": math.sin(2.0 * math.pi * hour / 24.0),
        "hour_cos": math.cos(2.0 * math.pi * hour / 24.0),
        "dow_sin": math.sin(2.0 * math.pi * dow / 7.0),
        "dow_cos": math.cos(2.0 * math.pi * dow / 7.0),
        "cpu_total": min(100.0, max(0.0, float(snapshot.get("cpu_total") or 0.0))),
        "ram_percent": min(100.0, max(0.0, float(snapshot.get("ram_percent") or 0.0))),
        "gpu_percent": min(100.0, max(0.0, float(snapshot.get("gpu_percent") or 0.0))),
        "proc_count": float(len(all_procs)),
        "max_top_cpu": max(cpus) if cpus else 0.0,
        "sum_top_cpu": float(sum(cpus)),
    }
    for name, keys in TOKEN_SIGNALS.items():
        feats[f"mass_{name}"] = _token_mass(counts, keys)
    return feats


def _synthetic_seed_rows() -> list[tuple[dict[str, float], str]]:
    """Hand-crafted routine priors (time + load + app mass) until user data exists."""
    rows: list[tuple[dict[str, float], str]] = []
    week_monday = datetime(2026, 6, 15, 0, 0, 0)  # Monday

    def stamp(weekday: int, hour: int, minute: int = 0) -> float:
        return (week_monday + timedelta(days=weekday, hours=hour, minutes=minute)).timestamp()

    def mass_counter(**weights: int) -> Counter[str]:
        c: Counter[str] = Counter()
        for cat, w in weights.items():
            if cat not in TOKEN_SIGNALS or w <= 0:
                continue
            pool = list(TOKEN_SIGNALS[cat])
            for i in range(min(w * 2, 12)):
                c[pool[i % len(pool)]] += 1
        return c

    def push(
        label: str,
        ts: float,
        cpu: float,
        ram: float,
        gpu: float,
        nproc: int,
        top_cpu: float,
        counts: Counter[str],
    ) -> None:
        snap: dict[str, Any] = {
            "timestamp": ts,
            "cpu_total": cpu,
            "ram_percent": ram,
            "gpu_percent": gpu,
            "all_procs": {i: {} for i in range(max(1, nproc))},
            "top_procs": [{"cpu": top_cpu}],
        }
        rows.append((build_behavior_features(snap, counts), label))

    # Weekday mornings Mon–Fri: coding / productivity / meeting
    for wd in range(0, 5):
        push("coding", stamp(wd, 8, 30), 41, 64, 12, 22, 28, mass_counter(coding=5, browsing=1))
        push("productivity", stamp(wd, 9, 15), 34, 60, 8, 20, 22, mass_counter(productivity=4, browsing=1))
        push("meeting", stamp(wd, 10, 0), 30, 58, 6, 18, 18, mass_counter(meeting=5, browsing=1))
        push("coding", stamp(wd, 11, 20), 48, 66, 15, 26, 35, mass_counter(coding=6, productivity=1))
        push("browsing", stamp(wd, 12, 30), 24, 56, 5, 17, 14, mass_counter(browsing=6))

    # Evenings Mon–Fri: gaming peak (example 8–10 PM)
    for wd in range(0, 5):
        push("gaming", stamp(wd, 19, 45), 78, 74, 55, 24, 62, mass_counter(gaming=8, entertainment=1))
        push("gaming", stamp(wd, 20, 30), 82, 76, 62, 26, 68, mass_counter(gaming=9))
        push("entertainment", stamp(wd, 21, 15), 44, 70, 28, 22, 30, mass_counter(entertainment=7, gaming=2))
        push("gaming", stamp(wd, 22, 0), 71, 72, 48, 21, 55, mass_counter(gaming=7))

    # Weekend Sat–Sun: afternoon media, evening gaming
    for wd in (5, 6):
        push("entertainment", stamp(wd, 14, 20), 38, 65, 22, 19, 28, mass_counter(entertainment=6, browsing=1))
        push("gaming", stamp(wd, 20, 0), 74, 73, 58, 23, 60, mass_counter(gaming=8))

    # Late night any day: light load browsing
    for wd in range(7):
        push("browsing", stamp(wd, 23, 30), 16, 50, 4, 12, 8, mass_counter(browsing=4))

    # Early weekday: productivity before standups
    for wd in range(0, 5):
        push("productivity", stamp(wd, 7, 10), 18, 49, 4, 15, 12, mass_counter(productivity=4))

    return rows


SEED_ROWS = _synthetic_seed_rows()
_seed_x = [f for f, _ in SEED_ROWS]
_seed_y = [y for _, y in SEED_ROWS]

model_lock = RLock()


def _build_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("vectorizer", DictVectorizer(sparse=False, sort=False)),
            (
                "clf",
                HistGradientBoostingClassifier(
                    max_iter=96,
                    max_depth=5,
                    learning_rate=0.08,
                    l2_regularization=0.9,
                    min_samples_leaf=4,
                    early_stopping=False,
                    random_state=42,
                ),
            ),
        ]
    )


model: Pipeline = _build_pipeline()
model.fit(_seed_x, _seed_y)


def predict_behavior_scores(snapshot: dict[str, Any], counts: Counter[str]) -> dict[str, float]:
    feats = build_behavior_features(snapshot, counts)
    with model_lock:
        active = model
    probs = active.predict_proba([feats])[0]
    classes = active.named_steps["clf"].classes_
    return {str(c): float(p) for c, p in zip(classes, probs)}


def _history_entry_to_row(entry: object) -> tuple[dict[str, float], str] | None:
    if not isinstance(entry, dict):
        return None
    label = _normalize_intent_label(
        entry.get("effective_intent") or entry.get("predicted_intent") or entry.get("intent")
    )
    if not label or label not in INTENT_LABELS:
        return None
    ts = entry.get("timestamp")
    if not isinstance(ts, (int, float)):
        return None
    before = entry.get("before") or {}
    snap: dict[str, Any] = {
        "timestamp": float(ts),
        "cpu_total": float(before.get("cpu_total") or 0.0),
        "ram_percent": float(before.get("ram_percent") or 0.0),
        "gpu_percent": float(before.get("gpu_percent") or 0.0),
        "all_procs": {i: {} for i in range(15)},
        "top_procs": [{"cpu": float(before.get("focus_cpu_percent") or before.get("cpu_total", 0) or 0.0)}],
    }
    c: Counter[str] = Counter()
    for key in ("focus_app", "active_app"):
        raw = entry.get(key)
        if raw:
            c.update(str(raw).lower().replace("-", " ").split())
    procs = entry.get("matched_processes", [])
    if isinstance(procs, list):
        for item in procs[:8]:
            if item:
                c.update(str(item).lower().replace("-", " ").split())
    return build_behavior_features(snap, c), label


def _collect_behavior_rows(history: Iterable[object]) -> list[tuple[dict[str, float], str]]:
    out: list[tuple[dict[str, float], str]] = []
    for item in history:
        row = _history_entry_to_row(item)
        if row:
            out.append(row)
    return out


def _history_label_profile(rows: Iterable[tuple[object, str]]) -> tuple[Counter[str], float]:
    counts: Counter[str] = Counter(label for _features, label in rows)
    total = sum(counts.values())
    dominance = (max(counts.values()) / total) if total else 0.0
    return counts, dominance


def update_behavior_model_from_history(history_data: Iterable[object]) -> dict[str, int | bool]:
    hist_rows = _collect_behavior_rows(history_data)
    if len(hist_rows) < MIN_HISTORY_ROWS:
        return {"updated": False, "history_rows": len(hist_rows), "training_rows": len(SEED_ROWS)}

    label_counts, dominance = _history_label_profile(hist_rows)
    if len(label_counts) < MIN_HISTORY_LABELS:
        return {
            "updated": False,
            "history_rows": len(hist_rows),
            "training_rows": len(SEED_ROWS),
            "label_count": len(label_counts),
        }
    if dominance > MAX_HISTORY_LABEL_DOMINANCE:
        return {
            "updated": False,
            "history_rows": len(hist_rows),
            "training_rows": len(SEED_ROWS),
            "dominance": round(dominance, 3),
        }

    train_x = list(_seed_x)
    train_y = list(_seed_y)
    train_x.extend(f for f, _ in hist_rows)
    train_y.extend(y for _, y in hist_rows)

    updated = clone(_build_pipeline())
    updated.fit(train_x, train_y)
    with model_lock:
        global model
        model = updated
    return {"updated": True, "history_rows": len(hist_rows), "training_rows": len(train_y)}


def reset_behavior_model() -> None:
    baseline = _build_pipeline()
    baseline.fit(_seed_x, _seed_y)
    with model_lock:
        global model
        model = baseline


__all__ = [
    "build_behavior_features",
    "predict_behavior_scores",
    "update_behavior_model_from_history",
    "reset_behavior_model",
    "MIN_HISTORY_ROWS",
]
