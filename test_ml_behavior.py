import unittest
from datetime import datetime
from collections import Counter

from ml_behavior import (
    predict_behavior_scores,
    reset_behavior_model,
    update_behavior_model_from_history,
)


class MLBehaviorTests(unittest.TestCase):
    def test_evening_gaming_pattern(self):
        ts = datetime(2026, 3, 31, 20, 30).timestamp()
        snap = {
            "timestamp": ts,
            "cpu_total": 78.0,
            "ram_percent": 72.0,
            "gpu_percent": 50.0,
            "all_procs": {i: {} for i in range(20)},
            "top_procs": [{"cpu": 62.0}],
        }
        counts = Counter(["steam", "valorant", "game"] * 4)
        scores = predict_behavior_scores(snap, counts)
        self.assertGreater(scores.get("gaming", 0), scores.get("coding", 0))

    def test_morning_work_pattern(self):
        ts = datetime(2026, 3, 30, 9, 5).timestamp()
        snap = {
            "timestamp": ts,
            "cpu_total": 36.0,
            "ram_percent": 58.0,
            "gpu_percent": 10.0,
            "all_procs": {i: {} for i in range(22)},
            "top_procs": [{"cpu": 24.0}],
        }
        counts = Counter(["code", "python", "git"] * 4)
        scores = predict_behavior_scores(snap, counts)
        self.assertGreater(scores.get("coding", 0), scores.get("gaming", 0))

    def test_retrain_from_feedback_requires_history(self):
        try:
            rows = [
                {
                    "timestamp": datetime(2026, 4, 1, 10, 0).timestamp(),
                    "effective_intent": "Coding",
                    "focus_app": "code",
                    "matched_processes": ["python3", "git"],
                    "before": {"cpu_total": 40.0, "ram_percent": 55.0, "focus_cpu_percent": 22.0},
                },
                {
                    "timestamp": datetime(2026, 4, 1, 21, 0).timestamp(),
                    "effective_intent": "Gaming",
                    "focus_app": "steam",
                    "matched_processes": ["steam", "game"],
                    "before": {"cpu_total": 80.0, "ram_percent": 70.0, "focus_cpu_percent": 55.0},
                },
                {
                    "timestamp": datetime(2026, 4, 2, 14, 0).timestamp(),
                    "effective_intent": "Meeting",
                    "focus_app": "zoom",
                    "matched_processes": ["zoom", "calendar"],
                    "before": {"cpu_total": 32.0, "ram_percent": 57.0, "focus_cpu_percent": 18.0},
                },
            ] * 3
            result = update_behavior_model_from_history(rows)
            self.assertTrue(result.get("updated"))
        finally:
            reset_behavior_model()

    def test_retrain_skips_low_coverage_history(self):
        try:
            rows = [
                {
                    "timestamp": datetime(2026, 4, 1, 10, 0).timestamp(),
                    "effective_intent": "Coding",
                    "focus_app": "google chrome",
                    "matched_processes": ["google chrome", "google chrome helper"],
                    "before": {"cpu_total": 40.0, "ram_percent": 55.0, "focus_cpu_percent": 22.0},
                }
                for _ in range(8)
            ]
            rows.extend(
                {
                    "timestamp": datetime(2026, 4, 1, 13, 0).timestamp(),
                    "effective_intent": "Browsing",
                    "focus_app": "google chrome",
                    "matched_processes": ["google chrome", "google chrome helper"],
                    "before": {"cpu_total": 20.0, "ram_percent": 50.0, "focus_cpu_percent": 10.0},
                }
                for _ in range(2)
            )
            result = update_behavior_model_from_history(rows)
            self.assertFalse(result.get("updated"))
        finally:
            reset_behavior_model()


if __name__ == "__main__":
    unittest.main()
