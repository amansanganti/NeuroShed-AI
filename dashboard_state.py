from __future__ import annotations

import json
from math import floor
from pathlib import Path
from statistics import mean
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DASHBOARD_STATE_PATH = BASE_DIR / "dashboard_state.json"
FEEDBACK_HISTORY_PATH = BASE_DIR / "feedback_history.json"


def load_feedback_history(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or FEEDBACK_HISTORY_PATH
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return []
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def load_dashboard_state(path: Path | None = None) -> dict[str, Any]:
    target = path or DASHBOARD_STATE_PATH
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}
    return payload if isinstance(payload, dict) else {}


def save_dashboard_state(payload: dict[str, Any], path: Path | None = None) -> None:
    target = path or DASHBOARD_STATE_PATH
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def summarize_feedback_history(history: list[dict[str, Any]]) -> dict[str, float | int]:
    cpu_reduction_points: list[float] = []
    focus_delta_points: list[float] = []

    for entry in history:
        performance_delta = ((entry.get("performance") or {}).get("delta") or {})
        cpu_delta = performance_delta.get("cpu")
        focus_delta = (entry.get("delta") or {}).get("focus_cpu_percent")

        if isinstance(cpu_delta, (int, float)):
            cpu_reduction_points.append(round(-float(cpu_delta), 1))
        if isinstance(focus_delta, (int, float)):
            focus_delta_points.append(round(float(focus_delta), 1))

    return {
        "cycles": len(history),
        "avg_cpu_reduction": round(mean(cpu_reduction_points), 1) if cpu_reduction_points else 0.0,
        "avg_focus_delta": round(mean(focus_delta_points), 1) if focus_delta_points else 0.0,
    }


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def build_performance_comparison(
    feedback: dict[str, Any] | None,
    snapshot: dict[str, Any] | None = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    feedback = feedback or {}
    snapshot = snapshot or {}
    performance = feedback.get("performance") or {}
    perf_before = performance.get("before") or {}
    perf_after = performance.get("after") or {}
    feedback_before = feedback.get("before") or {}
    feedback_after = feedback.get("after") or {}

    cpu_before = float(perf_before.get("cpu", feedback_before.get("cpu_total", snapshot.get("cpu_total", 0.0))) or 0.0)
    cpu_after = float(perf_after.get("cpu", feedback_after.get("cpu_total", snapshot.get("cpu_total", 0.0))) or 0.0)
    focus_before = float(feedback_before.get("focus_cpu_percent", 0.0) or 0.0)
    focus_after = float(feedback_after.get("focus_cpu_percent", focus_before) or focus_before)
    active_window = str(snapshot.get("active_window", "") or feedback.get("active_app") or "").lower()

    latency_before = round(_clamp(45.0 + cpu_before * 2.0 - min(focus_before, 120.0) * 0.08, 35.0, 280.0), 1)
    latency_after = round(_clamp(45.0 + cpu_after * 2.0 - min(focus_after, 120.0) * 0.08, 25.0, 280.0), 1)

    if any(token in active_window for token in ("valorant", "steam", "game", "riot", "minecraft", "fortnite")):
        fps_before = round(_clamp(120.0 - cpu_before * 0.45 + min(focus_before, 150.0) * 0.03, 28.0, 165.0), 1)
        fps_after = round(_clamp(120.0 - cpu_after * 0.45 + min(focus_after, 150.0) * 0.03, 28.0, 165.0), 1)
        fps_source = "estimated_game_fps"
    else:
        fps_before = round(_clamp(58.0 - cpu_before * 0.12 + min(focus_before, 100.0) * 0.01, 24.0, 60.0), 1)
        fps_after = round(_clamp(58.0 - cpu_after * 0.12 + min(focus_after, 100.0) * 0.01, 24.0, 60.0), 1)
        fps_source = "estimated_ui_fps"

    comparison_rows = [
        {"metric": "CPU %", "before": round(cpu_before, 1), "after": round(cpu_after, 1), "unit": "%", "source": "measured"},
        {
            "metric": "Response Time",
            "before": latency_before,
            "after": latency_after,
            "unit": "ms",
            "source": "measured" if "response_time_ms" in performance else "estimated_proxy",
        },
        {
            "metric": "FPS",
            "before": fps_before,
            "after": fps_after,
            "unit": "fps",
            "source": "measured" if "fps" in performance else fps_source,
        },
    ]
    return {
        "rows": comparison_rows,
        "estimated_metrics": [row["metric"] for row in comparison_rows if row["source"] != "measured"],
        "mode_label": "Dry-run / simulated" if dry_run else "Real / live apply",
        "comparison_ready": any(row["before"] or row["after"] for row in comparison_rows),
    }


def feedback_to_trend_rows(history: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in history[-limit:]:
        performance = entry.get("performance") or {}
        before = performance.get("before") or {}
        after = performance.get("after") or {}
        feedback_before = entry.get("before") or {}
        feedback_after = entry.get("after") or {}
        rows.append(
            {
                "timestamp": entry.get("timestamp"),
                "cycle": floor(float(entry.get("timestamp", 0) or 0)),
                "cpu_before": round(float(before.get("cpu", feedback_before.get("cpu_total", 0.0)) or 0.0), 1),
                "cpu_after": round(float(after.get("cpu", feedback_after.get("cpu_total", 0.0)) or 0.0), 1),
                "ram_before": round(float(before.get("memory", feedback_before.get("ram_percent", 0.0)) or 0.0), 1),
                "ram_after": round(float(after.get("memory", feedback_after.get("ram_percent", 0.0)) or 0.0), 1),
                "focus_cpu_delta": round(float((entry.get("delta") or {}).get("focus_cpu_percent", 0.0) or 0.0), 1),
                "confidence": int(float(entry.get("confidence", 0) or 0)),
            }
        )
    return rows
