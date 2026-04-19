"""
NeuroSched AI — Main Entry Point
Run with: sudo python3 main.py        (Linux, for real priority control)
           python3 main.py --demo     (No OS access, replays recorded feedback)
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

from dashboard_state import (
    build_performance_comparison,
    feedback_to_trend_rows,
    load_feedback_history,
    save_dashboard_state,
    summarize_feedback_history,
)
from demo_mode import DemoMonitor
from ml_intent import evaluate_intent_model_cv


def check_privileges() -> bool:
    """Warn if not running with elevated privileges."""
    if os.name == "nt":
        import ctypes

        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    return os.geteuid() == 0


def main() -> None:
    parser = argparse.ArgumentParser(description="NeuroSched AI — Intent-Aware Resource Manager")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Detect and log decisions without applying OS changes",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Replay feedback_history.json with synthetic snapshots and zero OS access",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=3,
        help="Monitoring interval in seconds (default: 3)",
    )
    parser.add_argument("--log", type=str, default="neurosched.log", help="Log file path")
    parser.add_argument("--dashboard", action="store_true", help="Print live terminal dashboard")
    args = parser.parse_args()

    feedback_history = load_feedback_history()
    accuracy_report = evaluate_intent_model_cv(feedback_history)
    base_dir = Path(__file__).resolve().parent

    if not args.demo and not args.dry_run:
        from permission_manager import PermissionManager

        if not PermissionManager(base_dir).has_valid_consent():
            print(
                "Live mode requires recorded optimization consent.\n"
                "Use the dashboard: approve 'Allow system optimization', or for automation only:\n"
                "NEUROSCHED_SKIP_CONSENT=1 python3 main.py\n"
                "Or use --dry-run / --demo to observe without OS changes."
            )
            sys.exit(2)

    is_privileged = False if args.demo else check_privileges()
    if args.demo:
        print("Demo mode enabled: replaying feedback_history.json with synthetic snapshots only.")
    elif is_privileged:
        print("Running with elevated privileges — full OS control enabled.")
    elif args.dry_run:
        print("Running in explicit dry-run mode — no OS changes will be applied.")
    else:
        print("\nWARNING: Not running as root/Administrator.")
        print("NeuroSched will still attempt live changes it can legally apply.")
        print("Priority boosts and Linux cgroup CPU/RAM limits still need elevated privileges.\n")

    mode_label = "DEMO (replay only)" if args.demo else ("DRY RUN (no OS changes)" if args.dry_run else "LIVE (applying OS changes)")
    print("NeuroSched AI starting...")
    print(f"   Mode     : {mode_label}")
    print(f"   Interval : every {args.interval}s")
    print(f"   Log file : {args.log}")
    if accuracy_report.get("available"):
        print(
            "   Intent CV: "
            f"{accuracy_report['accuracy_pct']}% accuracy "
            f"({accuracy_report['folds']}-fold, {accuracy_report['samples']} samples)"
        )
    else:
        print("   Intent CV: unavailable (not enough labeled data for cross-validation)")
    print()

    from intent_detector import IntentDetector
    from logger import NeuroLogger
    from scheduler import ResourceScheduler

    logger = NeuroLogger(args.log)
    detector = IntentDetector()
    scheduler = ResourceScheduler(dry_run=True if args.demo else args.dry_run, logger=logger)

    if args.demo:
        monitor = DemoMonitor(feedback_history)
    else:
        from monitor import SystemMonitor

        monitor = SystemMonitor()

    print("All modules loaded. AutoPilot is now ACTIVE.\n")
    print("-" * 60)

    cycle = 0
    try:
        while True:
            cycle += 1
            snapshot = monitor.snapshot()
            intent, confidence, scores = detector.detect(snapshot)
            scheduler.apply_intelligence(detector.last_analysis)

            if args.demo:
                history_for_cycle = monitor.demo_history_until_current_cycle()
                feedback = monitor.feedback_for_cycle()
            else:
                history_for_cycle = feedback_history
                feedback = {}

            actions = scheduler.apply(snapshot, intent, confidence, history=history_for_cycle)

            dashboard_payload = _build_dashboard_payload(
                cycle=cycle,
                snapshot=snapshot,
                intent=intent,
                confidence=confidence,
                scores=scores,
                actions=actions,
                analysis=detector.last_analysis,
                feedback=feedback,
                history_data=history_for_cycle,
                accuracy_report=accuracy_report,
                demo_mode=args.demo,
                dry_run=scheduler.dry_run,
                scheduler=scheduler,
            )
            save_dashboard_state(dashboard_payload)

            if args.dashboard:
                _print_dashboard(cycle, snapshot, intent, confidence, scores, actions, detector.last_analysis, feedback)
            else:
                _print_summary(cycle, intent, confidence, actions, detector.last_analysis, feedback)

            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\n\nNeuroSched AI stopped by user.")
        if not args.demo:
            scheduler.restore_all()
            print("All process priorities restored to default.")


def _build_dashboard_payload(
    cycle: int,
    snapshot: dict[str, Any],
    intent: str,
    confidence: int,
    scores: dict[str, Any],
    actions: list[str],
    analysis: dict[str, Any] | None,
    feedback: dict[str, Any],
    history_data: list[dict[str, Any]],
    accuracy_report: dict[str, Any],
    demo_mode: bool,
    dry_run: bool,
    scheduler: Any,
) -> dict[str, Any]:
    history_summary = summarize_feedback_history(history_data)
    performance_comparison = build_performance_comparison(feedback, snapshot, dry_run=dry_run)
    safety = {
        "safe_mode_enabled": True,
        "assessment": dict(scheduler.last_stability_assessment or {}),
        "protected_processes": scheduler.protected_process_report(),
        "suspended_processes": dict(scheduler.suspended_processes),
    }
    execution_mode = "Dry-run / simulated" if dry_run else "Real / live apply"
    return {
        "updated_at": time.time(),
        "cycle": cycle,
        "demo_mode": demo_mode,
        "dry_run": dry_run,
        "execution_mode": execution_mode,
        "intent": intent,
        "confidence": confidence,
        "scores": scores,
        "analysis": analysis or {},
        "actions": actions,
        "feedback": feedback,
        "performance_comparison": performance_comparison,
        "safety": safety,
        "controls": {
            "focus_mode_enabled": scheduler.focus_mode_enabled,
            "zero_lag_enabled": scheduler.zero_lag_enabled,
        },
        "explanation": {
            "decision_system": "Context-aware decision system",
            "inference": "Behavior-based inference with heuristic guardrails",
            "mode": execution_mode,
        },
        "snapshot": {
            "cpu_total": snapshot.get("cpu_total", 0.0),
            "ram_percent": snapshot.get("ram_percent", 0.0),
            "gpu_percent": snapshot.get("gpu_percent", 0.0),
            "cpu_temp": snapshot.get("cpu_temp", "N/A"),
            "active_window": snapshot.get("active_window", "Unknown"),
            "top_procs": snapshot.get("top_procs", []),
            "history": snapshot.get("history", []),
        },
        "trend": feedback_to_trend_rows(history_data),
        "history_summary": history_summary,
        "accuracy": accuracy_report,
    }


def _print_summary(
    cycle: int,
    intent: str,
    confidence: int,
    actions: list[str],
    analysis: dict[str, Any] | None = None,
    feedback: dict[str, Any] | None = None,
) -> None:
    ts = time.strftime("%H:%M:%S")
    recommendations = (analysis or {}).get("recommendations", {})
    focus_mode = "on" if recommendations.get("focus_mode") else "off"
    zero_lag = "on" if recommendations.get("zero_lag") else "off"
    aggression = recommendations.get("adaptive_aggression", 0)
    cpu_delta = ((feedback or {}).get("performance") or {}).get("delta", {}).get("cpu")
    cpu_note = f" | CPU delta:{float(cpu_delta):+4.1f}%" if isinstance(cpu_delta, (int, float)) else ""
    print(
        f"[{ts}] Cycle #{cycle:04d} | Intent: {intent:<14} ({confidence:3d}%) | "
        f"Focus:{focus_mode} ZeroLag:{zero_lag} Agg:{aggression} | Actions: {len(actions)}{cpu_note}"
    )
    for action in actions:
        print(f"         |- {action}")


def _print_dashboard(
    cycle: int,
    snapshot: dict[str, Any],
    intent: str,
    confidence: int,
    scores: dict[str, Any],
    actions: list[str],
    analysis: dict[str, Any] | None = None,
    feedback: dict[str, Any] | None = None,
) -> None:
    os.system("cls" if os.name == "nt" else "clear")
    recommendations = (analysis or {}).get("recommendations", {})
    signals = (analysis or {}).get("signals", {})
    ts = time.strftime("%H:%M:%S")
    perf_delta = ((feedback or {}).get("performance") or {}).get("delta", {})
    cpu_delta = perf_delta.get("cpu", 0.0)
    print("╔══════════════════════════════════════════════════════════╗")
    print("║           NeuroSched AI  —  AutoPilot ACTIVE            ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"  Time: {ts}   Cycle: #{cycle:04d}")
    print()
    print(f"  Detected Intent : {intent}  ({confidence}% confidence)")
    print(f"  Intent Scores   : " + "  ".join([f"{k}:{v}%" for k, v in scores.items()]))
    if signals.get("used_rule_fallback"):
        print("  Confidence Gate : ML below 55% -> using rule engine fallback")
    print(
        f"  Intelligence    : Focus={'ON' if recommendations.get('focus_mode') else 'OFF'}  "
        f"ZeroLag={'ON' if recommendations.get('zero_lag') else 'OFF'}  "
        f"Aggression={recommendations.get('adaptive_aggression', 0)}"
    )
    print()
    print(
        f"  CPU  : {snapshot['cpu_total']:5.1f}%   RAM: {snapshot['ram_percent']:5.1f}%   "
        f"Temp: {snapshot['cpu_temp']}   CPU delta: {float(cpu_delta):+4.1f}%"
    )
    print()
    print(f"  Active Window   : {str(snapshot['active_window'])[:50]}")
    print()
    print("  Top Processes:")
    for proc in snapshot["top_procs"][:6]:
        print(f"     {proc['name'][:28]:<28}  CPU:{proc['cpu']:5.1f}%  RAM:{proc['ram_mb']:6.0f}MB")
    print()
    print("  Actions Taken:")
    if actions:
        for action in actions:
            print(f"     -> {action}")
    else:
        print("     -> No changes needed — system balanced")
    print()
    print("  Press Ctrl+C to stop NeuroSched AI")


if __name__ == "__main__":
    main()
