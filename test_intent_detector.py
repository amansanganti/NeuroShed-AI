import time
import unittest
from datetime import datetime
from unittest.mock import patch

from app_config import load_intent_priority_config
from intelligence import IntelligenceEngine
from intent_detector import IntentDetector
from ml_intent import (
    evaluate_intent_model_cv,
    model,
    predict_intent,
    predict_intent_scores,
    reset_intent_model,
    update_intent_model_from_history,
)

# Fixed wall times so the behavior (time-pattern) model does not make tests flaky.
_TS_MON_MORNING = datetime(2026, 3, 30, 9, 15).timestamp()  # Monday — work block
_TS_MON_AFTERNOON = datetime(2026, 3, 30, 15, 20).timestamp()
_TS_TUE_MID = datetime(2026, 3, 31, 10, 30).timestamp()  # Tuesday — meeting / hybrid
_TS_TUE_EVEN_MEDIA = datetime(2026, 3, 31, 20, 45).timestamp()  # aligns with evening media seed


class IntentDetectorTests(unittest.TestCase):
    def setUp(self):
        self.detector = IntentDetector()

    def test_coding_snapshot_prefers_coding(self):
        snapshot = {
            "all_procs": {
                101: {"name": "code", "cpu": 12.0},
                102: {"name": "node", "cpu": 18.0},
                103: {"name": "git", "cpu": 4.0},
            },
            "top_procs": [
                {"name": "code", "cpu": 12.0},
                {"name": "node", "cpu": 18.0},
                {"name": "python3", "cpu": 7.0},
            ],
            "active_window": "main.py - Visual Studio Code",
            "cpu_total": 34.0,
            "timestamp": _TS_MON_MORNING,
        }
        intent, confidence, scores = self.detector.detect(snapshot)
        self.assertEqual(intent, "Coding")
        self.assertGreaterEqual(confidence, 90)
        self.assertIn("Coding", scores)

    def test_media_snapshot_prefers_media(self):
        snapshot = {
            "all_procs": {
                201: {"name": "spotify", "cpu": 8.0},
                202: {"name": "chrome", "cpu": 6.0},
            },
            "top_procs": [
                {"name": "spotify", "cpu": 8.0},
                {"name": "chrome", "cpu": 6.0},
            ],
            "active_window": "YouTube - Google Chrome",
            "cpu_total": 18.0,
            "timestamp": _TS_MON_AFTERNOON,
        }
        intent, confidence, _ = self.detector.detect(snapshot)
        self.assertEqual(intent, "Media")
        self.assertGreaterEqual(confidence, 90)

    def test_meeting_snapshot_prefers_meeting(self):
        snapshot = {
            "all_procs": {
                301: {"name": "zoom", "cpu": 20.0},
                302: {"name": "chrome", "cpu": 4.0},
            },
            "top_procs": [
                {"name": "zoom", "cpu": 20.0},
                {"name": "chrome", "cpu": 4.0},
            ],
            "active_window": "Zoom Meeting",
            "cpu_total": 27.0,
            "timestamp": _TS_TUE_MID,
        }
        intent, confidence, _ = self.detector.detect(snapshot)
        self.assertEqual(intent, "Meeting")
        self.assertGreaterEqual(confidence, 90)

    def test_window_activity_hint_boosts_media_detection(self):
        snapshot = {
            "all_procs": {
                401: {"name": "chrome", "cpu": 7.0},
            },
            "top_procs": [
                {"name": "chrome", "cpu": 7.0},
            ],
            "active_window": "Google Chrome",
            "window_activity": {
                "detected": [
                    {"label": "YouTube", "title": "Lo-fi mix - YouTube - Google Chrome"},
                ]
            },
            "cpu_total": 15.0,
            "timestamp": _TS_TUE_EVEN_MEDIA,
        }
        intent, confidence, _ = self.detector.detect(snapshot)
        self.assertEqual(intent, "Media")
        self.assertGreaterEqual(confidence, 90)

    def test_detector_exposes_intelligence_recommendations(self):
        snapshot = {
            "all_procs": {
                501: {"name": "zoom", "cpu": 24.0},
                502: {"name": "chrome", "cpu": 10.0},
            },
            "top_procs": [
                {"name": "zoom", "cpu": 24.0},
                {"name": "chrome", "cpu": 10.0},
            ],
            "active_window": "Quarterly Planning Meeting - Zoom",
            "cpu_total": 82.0,
            "ram_percent": 74.0,
            "timestamp": _TS_TUE_MID,
        }
        intent, confidence, _ = self.detector.detect(snapshot)
        self.assertEqual(intent, "Meeting")
        self.assertGreaterEqual(confidence, 80)
        self.assertTrue(self.detector.last_analysis["recommendations"]["focus_mode"])
        self.assertTrue(self.detector.last_analysis["recommendations"]["zero_lag"])

    def test_ml_signal_wins_when_heuristics_are_noisy(self):
        engine = IntelligenceEngine()
        snapshot = {
            "all_procs": {
                601: {"name": "zoom", "cpu": 4.0},
                602: {"name": "meeting-notes-helper", "cpu": 2.0},
            },
            "top_procs": [
                {"name": "zoom", "cpu": 4.0},
                {"name": "meeting-notes-helper", "cpu": 2.0},
            ],
            "active_window": "Zoom Meeting",
            "cpu_total": 16.0,
            "ram_percent": 42.0,
            "timestamp": _TS_TUE_MID,
        }

        decision = engine.analyze(snapshot, {})

        self.assertEqual(decision.intent, "Meeting")
        self.assertGreaterEqual(decision.scores["Meeting"], 85)
        self.assertLess(decision.scores["Browsing"], 40)

    def test_intent_priorities_load_from_config(self):
        priorities = load_intent_priority_config()
        self.assertEqual(priorities["Gaming"], "high")
        self.assertEqual(priorities["Coding"], "medium")
        self.assertEqual(priorities["Media"], "low")

    def test_ml_module_exposes_trained_model_and_scores(self):
        self.assertIsNotNone(model)
        label = predict_intent(["vscode", "terminal", "pytest"])
        scores = predict_intent_scores(["vscode", "terminal", "pytest"])
        self.assertEqual(label, "coding")
        self.assertIn("coding", scores)
        self.assertGreater(scores["coding"], scores["browsing"])

    def test_intent_model_can_retrain_from_history(self):
        history_rows = [
            {
                "effective_intent": "Coding",
                "active_app": "Visual Studio Code",
                "focus_app": "code",
                "matched_processes": ["code", "python3", "git"],
            },
            {
                "effective_intent": "Meeting",
                "active_app": "Zoom",
                "focus_app": "zoom",
                "matched_processes": ["zoom", "slack"],
            },
            {
                "effective_intent": "Media",
                "active_app": "Spotify",
                "focus_app": "spotify",
                "matched_processes": ["spotify"],
            },
            {
                "effective_intent": "Browsing",
                "active_app": "Google Chrome",
                "focus_app": "chrome",
                "matched_processes": ["chrome"],
            },
        ]

        try:
            result = update_intent_model_from_history(history_rows)
            self.assertTrue(result["updated"])
            self.assertGreaterEqual(result["history_rows"], 4)
        finally:
            reset_intent_model()

    def test_intent_cross_validation_reports_accuracy(self):
        history_rows = [
            {
                "effective_intent": "Coding",
                "active_app": "Visual Studio Code",
                "focus_app": "code",
                "matched_processes": ["code", "python3", "git"],
            },
            {
                "effective_intent": "Meeting",
                "active_app": "Zoom",
                "focus_app": "zoom",
                "matched_processes": ["zoom", "calendar"],
            },
            {
                "effective_intent": "Media",
                "active_app": "Spotify",
                "focus_app": "spotify",
                "matched_processes": ["spotify", "vlc"],
            },
            {
                "effective_intent": "Browsing",
                "active_app": "Google Chrome",
                "focus_app": "chrome",
                "matched_processes": ["chrome", "wikipedia"],
            },
        ]
        report = evaluate_intent_model_cv(history_rows)
        self.assertTrue(report["available"])
        self.assertGreaterEqual(report["accuracy_pct"], 65.0)
        self.assertGreaterEqual(report["samples"], 4)

    def test_intelligence_engine_uses_temporal_smoothing(self):
        engine = IntelligenceEngine()
        coding_snapshot = {
            "all_procs": {
                1: {"name": "code"},
                2: {"name": "python3"},
            },
            "top_procs": [{"name": "code"}, {"name": "python3"}],
            "active_window": "api.py - Visual Studio Code",
            "cpu_total": 40.0,
            "ram_percent": 52.0,
            "timestamp": _TS_MON_MORNING,
        }
        coding_snapshot_repeat = dict(coding_snapshot)
        coding_snapshot_repeat["timestamp"] = _TS_MON_MORNING + 60
        browsing_snapshot = {
            "all_procs": {
                3: {"name": "chrome"},
            },
            "top_procs": [{"name": "chrome"}],
            "active_window": "Search Results - Chrome",
            "cpu_total": 18.0,
            "ram_percent": 49.0,
            # Same morning window so behavior features stay "work-weighted"; token change drives Browsing.
            "timestamp": _TS_MON_MORNING + 300,
        }

        first = engine.analyze(coding_snapshot, {})
        second = engine.analyze(coding_snapshot_repeat, {})
        third = engine.analyze(browsing_snapshot, {})

        self.assertEqual(first.intent, "Coding")
        self.assertEqual(second.intent, "Coding")
        self.assertEqual(third.intent, "Browsing")
        self.assertGreater(third.analysis["signals"]["temporal_scores"]["Coding"], 0)
        self.assertIn("recent_intents", third.analysis["signals"])

    def test_low_ml_confidence_falls_back_to_rules(self):
        engine = IntelligenceEngine()
        snapshot = {
            "all_procs": {
                1: {"name": "alpha"},
                2: {"name": "beta"},
            },
            "top_procs": [{"name": "alpha"}, {"name": "beta"}],
            "active_window": "Alpha workspace",
            "cpu_total": 18.0,
            "ram_percent": 40.0,
            "timestamp": _TS_MON_MORNING,
        }

        decision = engine.analyze(snapshot, {"Meeting": "high"})

        self.assertTrue(decision.analysis["signals"]["used_rule_fallback"])
        self.assertEqual(decision.intent, "Meeting")
        self.assertGreaterEqual(decision.confidence, 55)

    def test_explicit_meeting_signal_beats_skewed_ml_scores(self):
        engine = IntelligenceEngine()
        snapshot = {
            "all_procs": {
                1: {"name": "zoom", "cpu": 22.0},
                2: {"name": "chrome", "cpu": 5.0},
            },
            "top_procs": [{"name": "zoom", "cpu": 22.0}, {"name": "chrome", "cpu": 5.0}],
            "active_window": "Weekly Sync - Zoom",
            "cpu_total": 31.0,
            "ram_percent": 48.0,
            "timestamp": _TS_TUE_MID,
        }

        with patch(
            "intelligence.predict_intent_scores",
            return_value={
                "coding": 0.99,
                "browsing": 0.60,
                "meeting": 0.02,
                "gaming": 0.01,
                "entertainment": 0.01,
                "productivity": 0.01,
            },
        ), patch(
            "intelligence.predict_behavior_scores",
            return_value={
                "coding": 0.97,
                "browsing": 0.50,
                "meeting": 0.02,
                "gaming": 0.01,
                "entertainment": 0.01,
                "productivity": 0.01,
            },
        ):
            decision = engine.analyze(snapshot, {})

        self.assertEqual(decision.intent, "Meeting")
        self.assertGreaterEqual(decision.scores["Meeting"], 80)


if __name__ == "__main__":
    unittest.main()
