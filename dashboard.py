from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st

from dashboard_state import (
    build_performance_comparison,
    feedback_to_trend_rows,
    load_dashboard_state,
    load_feedback_history,
    summarize_feedback_history,
)
from ml_intent import evaluate_intent_model_cv


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--refresh-seconds", type=int, default=3)
    args, _ = parser.parse_known_args(sys.argv[1:])
    return args


def _fallback_state() -> dict[str, Any]:
    history = load_feedback_history()
    latest = history[-1] if history else {}
    scores = _scores_from_feedback(history)
    confidence = int(float(latest.get("confidence", max(scores.values(), default=0)) or 0))
    return {
        "cycle": len(history),
        "demo_mode": True,
        "dry_run": True,
        "execution_mode": "Dry-run / simulated",
        "intent": latest.get("effective_intent") or latest.get("predicted_intent") or "Browsing",
        "confidence": confidence,
        "scores": scores,
        "analysis": {
            "signals": {
                "used_rule_fallback": False,
            }
        },
        "actions": [],
        "feedback": latest,
        "performance_comparison": build_performance_comparison(
            latest,
            {
                "cpu_total": float((latest.get("before") or {}).get("cpu_total", 0.0) or 0.0),
                "active_window": latest.get("active_app", "Demo replay"),
            },
            dry_run=True,
        ),
        "safety": {
            "safe_mode_enabled": True,
            "assessment": {"risk": "guarded", "reasons": ["demo replay mode"]},
            "protected_processes": {
                "always_protected_names": [],
                "protected_name_count": 0,
                "protected_patterns": [],
                "protected_pattern_count": 0,
            },
            "suspended_processes": {},
        },
        "controls": {"focus_mode_enabled": False, "zero_lag_enabled": False},
        "explanation": {
            "decision_system": "Context-aware decision system",
            "inference": "Behavior-based inference with heuristic guardrails",
            "mode": "Dry-run / simulated",
        },
        "snapshot": {
            "cpu_total": float((latest.get("before") or {}).get("cpu_total", 0.0) or 0.0),
            "ram_percent": float((latest.get("before") or {}).get("ram_percent", 0.0) or 0.0),
            "gpu_percent": 0.0,
            "cpu_temp": "N/A",
            "active_window": latest.get("active_app", "Demo replay"),
            "top_procs": [],
            "history": [],
        },
        "trend": feedback_to_trend_rows(history),
        "history_summary": summarize_feedback_history(history),
        "accuracy": evaluate_intent_model_cv(history),
    }


def _scores_from_feedback(history: list[dict[str, Any]]) -> dict[str, int]:
    latest = history[-1] if history else {}
    intent = latest.get("effective_intent") or latest.get("predicted_intent") or "Browsing"
    base_scores = {
        "Coding": 12,
        "Gaming": 12,
        "Meeting": 12,
        "Media": 12,
        "Productivity": 12,
        "Browsing": 12,
    }
    if intent in base_scores:
        base_scores[intent] = int(float(latest.get("confidence", 72) or 72))
    return dict(sorted(base_scores.items(), key=lambda item: item[1], reverse=True))


def _load_view_state(force_demo: bool) -> dict[str, Any]:
    state = {} if force_demo else load_dashboard_state()
    if not state:
        state = _fallback_state()
    if not state.get("accuracy"):
        history = load_feedback_history()
        state["accuracy"] = evaluate_intent_model_cv(history)
    if not state.get("trend"):
        history = load_feedback_history()
        state["trend"] = feedback_to_trend_rows(history)
        state["history_summary"] = summarize_feedback_history(history)
    return state


def _format_timestamp(value: Any) -> str:
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(float(value)).strftime("%H:%M:%S")
    return "n/a"


def main() -> None:
    args = _parse_args()
    st.set_page_config(page_title="NeuroSched AI Dashboard", page_icon="NS", layout="wide")

    with st.sidebar:
        st.header("Controls")
        auto_refresh = st.toggle("Auto refresh", value=True)
        refresh_seconds = st.slider("Refresh every (s)", min_value=2, max_value=10, value=max(2, args.refresh_seconds))
        if auto_refresh:
            st.markdown(f"<meta http-equiv='refresh' content='{refresh_seconds}'>", unsafe_allow_html=True)
        st.caption("Use `python3 main.py --demo` to populate live demo state without touching the OS.")

    state = _load_view_state(force_demo=args.demo)
    feedback = state.get("feedback") or {}
    snapshot = state.get("snapshot") or {}
    analysis = state.get("analysis") or {}
    signals = analysis.get("signals") or {}
    accuracy = state.get("accuracy") or {}
    history_summary = state.get("history_summary") or {}
    trend_rows = state.get("trend") or []
    performance_comparison = state.get("performance_comparison") or build_performance_comparison(
        state.get("feedback") or {},
        state.get("snapshot") or {},
        dry_run=bool(state.get("dry_run")),
    )
    safety = state.get("safety") or {}
    controls = state.get("controls") or {}
    explanation = state.get("explanation") or {}
    score_items = sorted((state.get("scores") or {}).items(), key=lambda item: item[1], reverse=True)

    performance = feedback.get("performance") or {}
    perf_before = performance.get("before") or {}
    perf_after = performance.get("after") or {}
    perf_delta = performance.get("delta") or {}
    used_rule_fallback = bool(signals.get("used_rule_fallback"))

    status_parts = []
    status_parts.append("Demo replay" if state.get("demo_mode") else "Live state")
    status_parts.append(str(state.get("execution_mode") or ("Dry run" if state.get("dry_run") else "Live apply")))
    if used_rule_fallback:
        status_parts.append("Rule fallback active")
    if safety.get("safe_mode_enabled"):
        status_parts.append("Safe mode enabled")

    st.title("NeuroSched AI Dashboard")
    st.caption(" | ".join(status_parts))

    top_cols = st.columns(5)
    top_cols[0].metric("Detected intent", str(state.get("intent", "Unknown")))
    top_cols[1].metric("Confidence", f"{int(float(state.get('confidence', 0) or 0))}%")
    top_cols[2].metric("Avg CPU reduction", f"{float(history_summary.get('avg_cpu_reduction', 0.0)):+.1f}%")
    top_cols[3].metric(
        "Before/after CPU",
        f"{float(perf_after.get('cpu', snapshot.get('cpu_total', 0.0)) or 0.0):.1f}%",
        delta=f"{float(perf_delta.get('cpu', 0.0) or 0.0):+.1f} pts",
        delta_color="inverse",
    )
    accuracy_value = "n/a"
    if accuracy.get("available"):
        accuracy_value = f"{float(accuracy.get('accuracy_pct', 0.0)):.1f}%"
    top_cols[4].metric("Intent CV accuracy", accuracy_value)

    secondary_cols = st.columns(4)
    secondary_cols[0].metric("System CPU", f"{float(snapshot.get('cpu_total', 0.0) or 0.0):.1f}%")
    secondary_cols[1].metric("System RAM", f"{float(snapshot.get('ram_percent', 0.0) or 0.0):.1f}%")
    secondary_cols[2].metric(
        "Focus CPU delta",
        f"{float((feedback.get('delta') or {}).get('focus_cpu_percent', 0.0) or 0.0):+.1f} pts",
    )
    secondary_cols[3].metric("Last update", _format_timestamp(snapshot.get("history", [{}])[-1].get("timestamp") if snapshot.get("history") else feedback.get("timestamp")))

    info_cols = st.columns(4)
    info_cols[0].metric("Mode", "Dry-run" if state.get("dry_run") else "Real")
    info_cols[1].metric("Zero-Lag Mode", "Enabled" if controls.get("zero_lag_enabled") else "Disabled")
    info_cols[2].metric("Focus Mode", "Enabled" if controls.get("focus_mode_enabled") else "Disabled")
    info_cols[3].metric("Safety Guard", str((safety.get("assessment") or {}).get("risk", "low")).title())

    st.subheader("System Intelligence")
    st.write(
        f"{explanation.get('decision_system', 'Context-aware decision system')} | "
        f"{explanation.get('inference', 'Behavior-based inference')} | "
        f"Mode: {explanation.get('mode', state.get('execution_mode', 'Unknown'))}"
    )

    st.subheader("Intent Confidence")
    for label, value in score_items:
        normalized = max(0.0, min(1.0, float(value) / 100.0))
        left, right = st.columns([2, 6])
        left.write(f"{label} `{int(float(value))}%`")
        right.progress(normalized)

    trend_df = pd.DataFrame(trend_rows)
    perf_cols = st.columns(2)
    with perf_cols[0]:
        st.subheader("Before vs After Graph")
        comparison_df = pd.DataFrame(performance_comparison.get("rows") or [])
        if not comparison_df.empty:
            chart_df = comparison_df.set_index("metric")[["before", "after"]]
            st.bar_chart(chart_df, height=280)
            estimated = performance_comparison.get("estimated_metrics") or []
            if estimated:
                st.caption("Estimated metrics: " + ", ".join(estimated) + " (proxy telemetry, clearly labeled).")
        else:
            st.info("No comparison data yet.")
    with perf_cols[1]:
        st.subheader("FPS / Response / CPU Comparison")
        comparison_df = pd.DataFrame(performance_comparison.get("rows") or [])
        if comparison_df.empty:
            st.info("No performance comparison data yet.")
        else:
            comparison_df["delta"] = comparison_df["after"] - comparison_df["before"]
            comparison_df["mode"] = performance_comparison.get("mode_label", "Unknown")
            st.dataframe(comparison_df, use_container_width=True, hide_index=True)

    st.subheader("Live Trend")
    if not trend_df.empty:
        chart_df = trend_df.copy()
        chart_df["label"] = chart_df["timestamp"].apply(_format_timestamp)
        chart_df = chart_df.set_index("label")[["cpu_before", "cpu_after", "ram_before", "ram_after"]]
        st.line_chart(chart_df, height=280)
    else:
        st.info("No trend data yet. Run a few demo/live cycles to populate the chart.")

    lower_cols = st.columns(2)

    with lower_cols[0]:
        st.subheader("Applied Actions")
        actions = state.get("actions") or []
        actions_df = pd.DataFrame(
            [{"step": index + 1, "action": action} for index, action in enumerate(actions)],
            columns=["step", "action"],
        )
        if actions_df.empty:
            st.dataframe(pd.DataFrame([{"step": 1, "action": "No actions captured in the current state yet."}]), use_container_width=True, hide_index=True)
        else:
            st.dataframe(actions_df, use_container_width=True, hide_index=True)

    with lower_cols[1]:
        st.subheader("Top Processes")
        top_processes = snapshot.get("top_procs") or []
        proc_df = pd.DataFrame(top_processes)
        if proc_df.empty:
            st.dataframe(pd.DataFrame([{"name": "No process snapshot available", "cpu": 0.0, "ram_mb": 0.0}]), use_container_width=True, hide_index=True)
        else:
            keep_cols = [col for col in ["name", "cpu", "ram_mb", "nice"] if col in proc_df.columns]
            st.dataframe(proc_df[keep_cols], use_container_width=True, hide_index=True)

    safety_cols = st.columns(2)
    with safety_cols[0]:
        st.subheader("Safety System")
        assessment = safety.get("assessment") or {}
        reasons = assessment.get("reasons") or []
        st.write(f"Safe mode enabled: {'Yes' if safety.get('safe_mode_enabled') else 'No'}")
        st.write(f"Risk level: {str(assessment.get('risk', 'low')).title()}")
        if reasons:
            st.caption("Guard reasons: " + ", ".join(reasons))
        if state.get("dry_run"):
            st.info("Real vs simulation clarity: this run is labeled dry-run, and pause actions are shown as simulated.")
    with safety_cols[1]:
        st.subheader("Protected Processes")
        protected_info = safety.get("protected_processes") or {}
        protected = protected_info.get("protected_patterns") or []
        protected_names = protected_info.get("always_protected_names") or []
        suspended = safety.get("suspended_processes") or {}
        st.write(f"Protected patterns: {len(protected)}")
        st.write(f"Always-protected names: {len(protected_names)}")
        st.write(f"Paused background apps: {len(suspended)}")
        if protected[:8]:
            st.caption("Examples: " + ", ".join(protected[:8]))

    st.subheader("Recent Feedback")
    feedback_rows = load_feedback_history()[-12:]
    feedback_df = pd.DataFrame(
        [
            {
                "time": _format_timestamp(item.get("timestamp")),
                "intent": item.get("effective_intent") or item.get("predicted_intent"),
                "confidence": int(float(item.get("confidence", 0) or 0)),
                "result": item.get("result"),
                "cpu_delta": float(((item.get("performance") or {}).get("delta") or {}).get("cpu", 0.0) or 0.0),
                "focus_delta": float((item.get("delta") or {}).get("focus_cpu_percent", 0.0) or 0.0),
            }
            for item in feedback_rows
        ]
    )
    if feedback_df.empty:
        st.info("No feedback history found yet.")
    else:
        st.dataframe(feedback_df, use_container_width=True, hide_index=True)

    if accuracy.get("available"):
        st.caption(
            f"Intent model cross-validation: {accuracy['accuracy_pct']}% accuracy "
            f"using {accuracy['folds']}-fold CV across {accuracy['samples']} labeled samples."
        )
    else:
        st.caption("Intent model cross-validation is unavailable until the dataset has enough labeled samples.")


if __name__ == "__main__":
    main()
