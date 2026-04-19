import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import backend


class FeedbackPersistenceTests(unittest.TestCase):
    def test_feedback_history_round_trips_through_json_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            feedback_path = Path(tmpdir) / "feedback_history.json"
            with patch.object(backend, "FEEDBACK_HISTORY_PATH", feedback_path):
                service = backend.NeuroSchedService()
                service.feedback_history = [
                    {
                        "result": "improved",
                        "summary": "CPU went down",
                        "adaptive_aggression": 1,
                    }
                ]
                service._save_feedback_history()

                reloaded_service = backend.NeuroSchedService()
                self.assertEqual(len(reloaded_service.feedback_history), 1)
                self.assertEqual(reloaded_service.feedback_history[0]["result"], "improved")

    def test_service_updates_model_from_history_in_background(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            feedback_path = Path(tmpdir) / "feedback_history.json"
            feedback_path.write_text("[]", encoding="utf-8")

            with patch.object(backend, "FEEDBACK_HISTORY_PATH", feedback_path), patch.object(
                backend,
                "update_model_from_history",
                side_effect=lambda history: {"updated": False, "history_rows": len(history), "training_rows": 0},
            ) as mock_feedback_update, patch.object(
                backend,
                "update_intent_model_from_history",
                side_effect=lambda history: {"updated": False, "history_rows": len(history), "training_rows": 0},
            ) as mock_intent_update:
                service = backend.NeuroSchedService()

                deadline = time.time() + 1.0
                while (mock_feedback_update.call_count == 0 or mock_intent_update.call_count == 0) and time.time() < deadline:
                    time.sleep(0.02)

                self.assertGreaterEqual(mock_feedback_update.call_count, 1)
                self.assertGreaterEqual(mock_intent_update.call_count, 1)
                self.assertIsNotNone(service._model_update_thread)

    def test_manual_control_override_persists_after_intelligence_update(self):
        service = backend.NeuroSchedService()
        service.update_controls({"zero_lag_enabled": True, "focus_mode_enabled": True})

        service.scheduler.apply_intelligence(
            {
                "recommendations": {
                    "zero_lag": False,
                    "focus_mode": False,
                    "adaptive_aggression": 1,
                }
            }
        )
        service._apply_control_preferences()

        state = service.get_control_state()
        self.assertTrue(state["zero_lag_enabled"])
        self.assertTrue(state["focus_mode_enabled"])
        self.assertEqual(state["zero_lag_source"], "manual")
        self.assertEqual(state["focus_mode_source"], "manual")

    def test_workload_profile_tracks_focus_target_requirement(self):
        service = backend.NeuroSchedService()
        service.update_controls({"focus_mode_enabled": True})

        profile = service.get_workload_profile()
        self.assertTrue(profile["focus_target_required"])

        saved = service.set_workload_profile({"focus_target_app": "Cursor", "priority_apps": ["coding", "chrome"]})
        self.assertEqual(saved["focus_target_app"], "Cursor")
        self.assertFalse(saved["focus_target_required"])
        self.assertEqual(saved["effective_intent"], "Coding")

    def test_stability_guard_restores_on_severe_regression(self):
        service = backend.NeuroSchedService()
        payload = {
            "mode": "apply",
            "feedback": {
                "result": "regressed",
                "after": {"cpu_total": 97.0, "ram_percent": 95.0},
                "performance": {"delta": {"cpu": 14.0}},
            },
        }
        service.scheduler.last_stability_assessment = {"risk": "high"}

        with patch.object(service.scheduler, "restore_all") as mock_restore:
            event = service._enforce_stability_guard(payload)

        self.assertIsNotNone(event)
        self.assertEqual(event["level"], "emergency")
        mock_restore.assert_called_once_with(verbose=False)


if __name__ == "__main__":
    unittest.main()
