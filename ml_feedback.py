from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from threading import RLock

from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.pipeline import Pipeline


RAW_TRAINING_ROWS = [
    ({"result": "regressed", "intent": "Gaming", "predicted_intent": "Gaming", "confidence_bucket": "high", "system_cpu_usage": 84.0, "process_cpu_usage": 68.0, "cpu_delta": 12.0, "memory_delta": 4.0, "focus_delta": -8.0, "current_aggression": 0, "focus_app": "valorant", "hour_of_day": 21.0, "time_of_day_bucket": "evening", "app_usage_frequency": 72.0, "past_performance_impact": 24.0}, 2),
    ({"result": "regressed", "intent": "Coding", "predicted_intent": "Coding", "confidence_bucket": "high", "system_cpu_usage": 76.0, "process_cpu_usage": 59.0, "cpu_delta": 8.0, "memory_delta": 2.5, "focus_delta": -4.0, "current_aggression": 1, "focus_app": "code", "hour_of_day": 11.0, "time_of_day_bucket": "morning", "app_usage_frequency": 81.0, "past_performance_impact": 31.0}, 2),
    ({"result": "regressed", "intent": "Meeting", "predicted_intent": "Meeting", "confidence_bucket": "medium", "system_cpu_usage": 64.0, "process_cpu_usage": 47.0, "cpu_delta": 5.0, "memory_delta": 3.0, "focus_delta": -2.0, "current_aggression": 0, "focus_app": "zoom", "hour_of_day": 15.0, "time_of_day_bucket": "afternoon", "app_usage_frequency": 58.0, "past_performance_impact": 40.0}, 1),
    ({"result": "stable", "intent": "Coding", "predicted_intent": "Coding", "confidence_bucket": "high", "system_cpu_usage": 43.0, "process_cpu_usage": 34.0, "cpu_delta": 0.5, "memory_delta": 0.5, "focus_delta": 1.0, "current_aggression": 0, "focus_app": "code", "hour_of_day": 10.0, "time_of_day_bucket": "morning", "app_usage_frequency": 78.0, "past_performance_impact": 52.0}, 0),
    ({"result": "stable", "intent": "Browsing", "predicted_intent": "Browsing", "confidence_bucket": "medium", "system_cpu_usage": 31.0, "process_cpu_usage": 19.0, "cpu_delta": 1.0, "memory_delta": 0.0, "focus_delta": 0.0, "current_aggression": 1, "focus_app": "chrome", "hour_of_day": 13.0, "time_of_day_bucket": "afternoon", "app_usage_frequency": 65.0, "past_performance_impact": 49.0}, 1),
    ({"result": "stable", "intent": "Media", "predicted_intent": "Media", "confidence_bucket": "medium", "system_cpu_usage": 36.0, "process_cpu_usage": 27.0, "cpu_delta": -1.0, "memory_delta": 0.0, "focus_delta": 2.0, "current_aggression": 1, "focus_app": "spotify", "hour_of_day": 20.0, "time_of_day_bucket": "evening", "app_usage_frequency": 61.0, "past_performance_impact": 55.0}, 1),
    ({"result": "improved", "intent": "Coding", "predicted_intent": "Coding", "confidence_bucket": "high", "system_cpu_usage": 69.0, "process_cpu_usage": 56.0, "cpu_delta": -9.0, "memory_delta": -3.0, "focus_delta": 5.0, "current_aggression": 2, "focus_app": "code", "hour_of_day": 9.0, "time_of_day_bucket": "morning", "app_usage_frequency": 84.0, "past_performance_impact": 68.0}, 1),
    ({"result": "improved", "intent": "Media", "predicted_intent": "Media", "confidence_bucket": "medium", "system_cpu_usage": 52.0, "process_cpu_usage": 33.0, "cpu_delta": -6.0, "memory_delta": -2.0, "focus_delta": 3.0, "current_aggression": 1, "focus_app": "spotify", "hour_of_day": 19.0, "time_of_day_bucket": "evening", "app_usage_frequency": 59.0, "past_performance_impact": 63.0}, 0),
    ({"result": "improved", "intent": "Browsing", "predicted_intent": "Browsing", "confidence_bucket": "low", "system_cpu_usage": 28.0, "process_cpu_usage": 17.0, "cpu_delta": -4.0, "memory_delta": -1.0, "focus_delta": 1.0, "current_aggression": 1, "focus_app": "chrome", "hour_of_day": 23.0, "time_of_day_bucket": "night", "app_usage_frequency": 67.0, "past_performance_impact": 60.0}, 0),
    ({"result": "no_change", "intent": "Browsing", "predicted_intent": "Browsing", "confidence_bucket": "medium", "system_cpu_usage": 24.0, "process_cpu_usage": 14.0, "cpu_delta": 0.0, "memory_delta": 0.0, "focus_delta": 0.0, "current_aggression": 0, "focus_app": "chrome", "hour_of_day": 14.0, "time_of_day_bucket": "afternoon", "app_usage_frequency": 66.0, "past_performance_impact": 50.0}, 0),
    ({"result": "no_feedback", "intent": "Browsing", "predicted_intent": "Browsing", "confidence_bucket": "medium", "system_cpu_usage": 26.0, "process_cpu_usage": 15.0, "cpu_delta": 0.0, "memory_delta": 0.0, "focus_delta": 0.0, "current_aggression": 1, "focus_app": "chrome", "hour_of_day": 16.0, "time_of_day_bucket": "afternoon", "app_usage_frequency": 66.0, "past_performance_impact": 50.0}, 1),
]

PRIORITY_TO_AGGRESSION = {
    "high": 0,
    "above": 0,
    "normal": 0,
    "below": 1,
    "idle": 2,
}
AGGRESSION_TO_PRIORITY = {
    0: "normal",
    1: "below",
    2: "idle",
}
MIN_HISTORY_ROWS = 4


def _build_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("vectorizer", DictVectorizer(sparse=False, sort=False)),
            (
                "classifier",
                HistGradientBoostingClassifier(
                    max_iter=128,
                    max_depth=6,
                    learning_rate=0.06,
                    l2_regularization=0.85,
                    min_samples_leaf=2,
                    early_stopping=False,
                    random_state=42,
                ),
            ),
        ]
    )


def _bucket_confidence(confidence: int | float) -> str:
    value = float(confidence or 0.0)
    if value >= 80:
        return "high"
    if value >= 55:
        return "medium"
    return "low"


def _normalize_intent(intent: str | None) -> str:
    value = str(intent or "Browsing").strip()
    return value or "Browsing"


def _coerce_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _coerce_aggression(value: object, default: int = 0) -> int:
    try:
        return max(0, min(2, int(value)))
    except (TypeError, ValueError):
        return default


def _normalize_priority_level(value: object, fallback_aggression: int = 0) -> str:
    raw = str(value or "").strip().lower()
    if raw in PRIORITY_TO_AGGRESSION:
        return raw
    return AGGRESSION_TO_PRIORITY.get(_coerce_aggression(fallback_aggression), "normal")


def _normalize_process_cpu(value: object) -> float:
    return max(0.0, min(100.0, _coerce_float(value, 0.0)))


def _extract_timestamp(feedback: dict) -> datetime:
    raw_timestamp = feedback.get("timestamp")
    if isinstance(raw_timestamp, (int, float)):
        return datetime.fromtimestamp(float(raw_timestamp))
    if isinstance(raw_timestamp, str):
        try:
            return datetime.fromisoformat(raw_timestamp)
        except ValueError:
            pass
    return datetime.now()


def _time_of_day_bucket(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def _focus_app_label(feedback: dict, fallback_intent: str) -> str:
    label = feedback.get("focus_app") or feedback.get("active_app")
    matched_processes = feedback.get("matched_processes", [])
    if not label and isinstance(matched_processes, list) and matched_processes:
        label = matched_processes[0]
    value = str(label or fallback_intent or "general").strip().lower()
    return value or "general"


def _performance_impact_value(entry: dict) -> float:
    performance_delta = entry.get("performance", {}).get("delta", {})
    cpu_impact = -_coerce_float(performance_delta.get("cpu", 0.0))
    memory_impact = -_coerce_float(performance_delta.get("memory", 0.0))
    combined = cpu_impact * 3.0 + memory_impact * 2.0
    return max(-100.0, min(100.0, combined))


def _history_context(feedback: dict, intent: str, history_data: Iterable[dict] | None = None) -> dict[str, object]:
    history_rows = [item for item in (history_data or []) if isinstance(item, dict)]
    focus_app = _focus_app_label(feedback, intent)
    normalized_intent = _normalize_intent(intent)

    app_counter: Counter[str] = Counter()
    relevant_impacts: list[float] = []
    for entry in history_rows[-25:]:
        entry_intent = _normalize_intent(entry.get("effective_intent", entry.get("predicted_intent", entry.get("intent", "Browsing"))))
        entry_app = _focus_app_label(entry, entry_intent)
        app_counter[entry_app] += 1
        if entry_app == focus_app or entry_intent == normalized_intent:
            relevant_impacts.append(_performance_impact_value(entry))

    total_history = max(1, len(history_rows))
    app_usage_frequency = min(100.0, (app_counter.get(focus_app, 0) / total_history) * 100.0)
    past_performance_impact = 50.0
    if relevant_impacts:
        average_impact = sum(relevant_impacts[-5:]) / min(5, len(relevant_impacts))
        past_performance_impact = max(0.0, min(100.0, 50.0 + average_impact))

    captured_at = _extract_timestamp(feedback)
    return {
        "focus_app": focus_app,
        "hour_of_day": float(captured_at.hour),
        "time_of_day_bucket": _time_of_day_bucket(captured_at.hour),
        "app_usage_frequency": round(app_usage_frequency, 1),
        "past_performance_impact": round(past_performance_impact, 1),
    }


def _feedback_features(
    feedback: dict,
    intent: str,
    confidence: int,
    current_aggression: int,
    history_data: Iterable[dict] | None = None,
) -> dict[str, object]:
    performance_delta = feedback.get("performance", {}).get("delta", {})
    performance_before = feedback.get("performance", {}).get("before", {})
    before = feedback.get("before", {})
    focus_delta = feedback.get("delta", {})
    history_context = _history_context(feedback, intent, history_data)
    previous_priority_level = _normalize_priority_level(
        feedback.get("previous_priority_level"),
        feedback.get("adaptive_aggression", current_aggression),
    )
    return {
        "result": str(feedback.get("result", "stable")),
        "outcome": str(feedback.get("result", "stable")),
        "intent": _normalize_intent(intent),
        "predicted_intent": _normalize_intent(feedback.get("predicted_intent", intent)),
        "confidence_bucket": _bucket_confidence(confidence),
        "system_cpu_usage": _coerce_float(before.get("cpu_total", performance_before.get("cpu", 0.0))),
        "process_cpu_usage": _normalize_process_cpu(before.get("focus_cpu_percent", 0.0)),
        "previous_priority_level": previous_priority_level,
        "previous_priority_aggression": PRIORITY_TO_AGGRESSION.get(previous_priority_level, current_aggression),
        "cpu_delta": float(performance_delta.get("cpu", 0.0)),
        "memory_delta": float(performance_delta.get("memory", 0.0)),
        "focus_delta": float(focus_delta.get("focus_cpu_percent", 0.0)),
        "current_aggression": int(current_aggression),
        "focus_app": history_context["focus_app"],
        "hour_of_day": history_context["hour_of_day"],
        "time_of_day_bucket": history_context["time_of_day_bucket"],
        "app_usage_frequency": history_context["app_usage_frequency"],
        "past_performance_impact": history_context["past_performance_impact"],
    }


TRAINING_ROWS = list(RAW_TRAINING_ROWS)
_train_x = [row for row, _target in TRAINING_ROWS]
_train_y = [target for _row, target in TRAINING_ROWS]

model_lock = RLock()
model: Pipeline = _build_pipeline()
model.fit(_train_x, _train_y)


def _history_feedback_to_training_row(entry: dict, history_context: Iterable[dict] | None = None) -> tuple[dict[str, object], int] | None:
    if not isinstance(entry, dict):
        return None

    target = entry.get("ml_recommended_aggression", entry.get("adaptive_aggression"))
    target_aggression = _coerce_aggression(target, default=-1)
    if target_aggression not in {0, 1, 2}:
        return None

    confidence = int(_coerce_float(entry.get("confidence", 60), default=60.0))
    current_aggression = _coerce_aggression(entry.get("adaptive_aggression", 0))
    intent = _normalize_intent(entry.get("predicted_intent", entry.get("intent", "Browsing")))
    features = _feedback_features(entry, intent, confidence, current_aggression, history_context)
    return features, target_aggression


def _collect_history_training_rows(history_data: Iterable[dict]) -> list[tuple[dict[str, object], int]]:
    rows: list[tuple[dict[str, object], int]] = []
    prior_rows: list[dict] = []
    for item in history_data:
        row = _history_feedback_to_training_row(item, prior_rows)
        if row is not None:
            rows.append(row)
        if isinstance(item, dict):
            prior_rows.append(item)
    return rows


def update_model_from_history(history_data: Iterable[dict]) -> dict[str, int | bool]:
    history_rows = _collect_history_training_rows(history_data)
    if len(history_rows) < MIN_HISTORY_ROWS:
        return {"updated": False, "history_rows": len(history_rows), "training_rows": len(TRAINING_ROWS)}

    labels = {target for _features, target in history_rows}
    if len(labels) < 2:
        return {"updated": False, "history_rows": len(history_rows), "training_rows": len(TRAINING_ROWS)}

    train_x = [row for row, _target in TRAINING_ROWS]
    train_y = [target for _row, target in TRAINING_ROWS]
    train_x.extend(features for features, _target in history_rows)
    train_y.extend(target for _features, target in history_rows)

    updated_model = clone(_build_pipeline())
    updated_model.fit(train_x, train_y)

    with model_lock:
        global model
        model = updated_model

    return {
        "updated": True,
        "history_rows": len(history_rows),
        "training_rows": len(train_y),
    }


def predict_optimal_aggression(
    feedback: dict,
    intent: str,
    confidence: int,
    current_aggression: int,
    history_data: Iterable[dict] | None = None,
) -> int:
    features = _feedback_features(feedback, intent, confidence, current_aggression, history_data)
    with model_lock:
        active_model = model
    return int(active_model.predict([features])[0])
