import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path

import scheduler as scheduler_module
from ml_feedback import _feedback_features, predict_optimal_aggression, update_model_from_history
from scheduler import INTENT_RULES, RAM_LIMITS, ResourceScheduler


class SchedulerConfigTests(unittest.TestCase):
    def test_scheduler_rules_loaded_from_config(self):
        self.assertIn("Coding", INTENT_RULES)
        self.assertIn("chrome|firefox|edge", INTENT_RULES["Coding"])
        self.assertEqual(INTENT_RULES["Coding"]["chrome|firefox|edge"], "normal")

    def test_ram_limits_loaded_from_config(self):
        self.assertIn("Coding", RAM_LIMITS)
        self.assertEqual(RAM_LIMITS["Coding"]["spotify"], 250)

    def test_adaptive_priority_throttles_background_levels_only(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.adaptive_aggression = 2
        self.assertEqual(scheduler._adapt_priority_level("normal"), "idle")
        self.assertEqual(scheduler._adapt_priority_level("below"), "idle")
        self.assertEqual(scheduler._adapt_priority_level("high"), "high")

    def test_compute_priority_score_uses_weighted_formula(self):
        scheduler = ResourceScheduler(dry_run=True)
        score = scheduler.compute_priority_score(
            {"name": "code", "cpu": 72.0},
            {"intent": "Coding", "confidence": 90, "cpu_total": 81.0, "ram_percent": 68.0, "gpu_percent": 12.0},
            [{"result": "improved"}],
        )
        self.assertGreaterEqual(score["score"], 60.0)
        self.assertGreater(score["intent_weight"], 50.0)
        self.assertGreater(score["system_load"], 60.0)

    def test_resolve_priority_level_uses_high_score_bucket(self):
        scheduler = ResourceScheduler(dry_run=True)
        resolved, details = scheduler._resolve_priority_level(
            "normal",
            {"name": "code", "cpu": 72.0},
            {"intent": "Coding", "confidence": 90, "cpu_total": 81.0, "ram_percent": 68.0, "gpu_percent": 12.0},
            [{"result": "improved"}],
            is_foreground=True,
        )
        self.assertIn(resolved, {"high", "above"})
        self.assertEqual(details["bucket"], "high")

    def test_resolve_priority_level_relaxes_low_score_processes_to_background(self):
        scheduler = ResourceScheduler(dry_run=True)
        resolved, details = scheduler._resolve_priority_level(
            "above",
            {"name": "spotify", "cpu": 4.0},
            {"intent": "Coding", "confidence": 40, "cpu_total": 18.0, "ram_percent": 34.0, "gpu_percent": 0.0},
            [{"result": "regressed"}],
            is_foreground=False,
        )
        self.assertIn(resolved, {"below", "idle"})
        self.assertEqual(details["bucket"], "low")

    def test_rank_processes_sorts_highest_score_first(self):
        scheduler = ResourceScheduler(dry_run=True)
        ranked = scheduler._rank_processes(
            [
                {"pid": 1, "score_details": {"score": 45.0}},
                {"pid": 2, "score_details": {"score": 91.0}},
                {"pid": 3, "score_details": {"score": 62.0}},
            ]
        )
        self.assertEqual([item["pid"] for item in ranked], [2, 3, 1])
        self.assertEqual(ranked[0]["rank"], 1)

    def test_apply_uses_global_process_ranking_for_priority_assignment(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.last_intelligence = {
            "intent": "Coding",
            "signals": {
                "ml_scores": {
                    "Coding": 96.0,
                    "Browsing": 10.0,
                }
            },
        }
        snapshot = {
            "cpu_total": 74.0,
            "ram_percent": 66.0,
            "gpu_percent": 10.0,
            "active_window": "main.py - Visual Studio Code",
            "all_procs": {
                101: {"name": "code", "cpu": 71.0, "ram_mb": 900.0, "nice": 0},
                102: {"name": "spotify", "cpu": 6.0, "ram_mb": 180.0, "nice": 0},
                103: {"name": "backupd", "cpu": 2.0, "ram_mb": 120.0, "nice": 0},
            },
        }

        scheduler.apply(snapshot, "Coding", 90, history=[{"result": "improved"}])

        ranked_names = [item["name"] for item in scheduler.last_ranked_processes]
        self.assertEqual(ranked_names[0], "code")
        self.assertEqual(scheduler.last_priority_scores[101]["rank_bucket"], "high")
        self.assertEqual(scheduler.last_priority_scores[103]["rank_bucket"], "low")
        self.assertGreater(scheduler.last_priority_scores[101]["ml_global_score"], scheduler.last_priority_scores[102]["ml_global_score"])
        self.assertTrue(scheduler.last_decision_logs)
        self.assertEqual(scheduler.last_decision_logs[0]["name"], "code")
        self.assertIn("Top rank", scheduler.last_decision_logs[0]["reason"])

    def test_global_ml_ranking_reorders_processes_across_snapshot(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.last_intelligence = {
            "intent": "Meeting",
            "signals": {
                "ml_scores": {
                    "Meeting": 95.0,
                    "Browsing": 15.0,
                    "Coding": 12.0,
                }
            },
        }
        processes = [
            {
                "pid": 1,
                "name": "zoom",
                "process": {"name": "zoom", "cpu": 18.0},
                "base_level": "normal",
                "source": "ml rank",
                "is_foreground": True,
                "score_details": {"score": 44.0, "process_cpu": 18.0, "intent_weight": 42.0, "history_score": 50.0, "system_load": 60.0},
            },
            {
                "pid": 2,
                "name": "chrome",
                "process": {"name": "chrome", "cpu": 26.0},
                "base_level": "normal",
                "source": "ml rank",
                "is_foreground": False,
                "score_details": {"score": 52.0, "process_cpu": 26.0, "intent_weight": 35.0, "history_score": 50.0, "system_load": 60.0},
            },
        ]

        ranked = scheduler._rank_processes(processes)

        self.assertEqual(ranked[0]["name"], "zoom")
        self.assertGreater(ranked[0]["score_details"]["ml_global_score"], ranked[1]["score_details"]["ml_global_score"])
        self.assertGreater(ranked[0]["score_details"]["score"], ranked[1]["score_details"]["score"])

    def test_decision_explainability_logs_reason_components(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.last_intelligence = {"intent": "Gaming"}
        candidate = {
            "process": {"name": "valorant"},
            "is_foreground": True,
        }
        score_details = {
            "process_cpu": 81.0,
            "intent_weight": 88.0,
            "history_score": 72.0,
            "system_load": 79.0,
            "rank_bucket": "high",
            "bucket": "high",
        }

        reason = scheduler._explain_decision(candidate, score_details, "high")

        self.assertIn("High CPU", reason)
        self.assertIn("Gaming intent", reason)
        self.assertIn("Past improvement", reason)
        self.assertIn("High system load", reason)
        self.assertIn("Foreground app", reason)

    def test_regression_feedback_reduces_cpu_weight_and_aggression(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(
                scheduler_module,
                "SCORING_STATE_PATH",
                Path(tmpdir) / "scoring_state.json",
            ):
                local_scheduler = ResourceScheduler(dry_run=True)
                local_scheduler.adaptive_aggression = 2
                before = dict(local_scheduler.priority_scoring["weights"])

                feedback = {"result": "regressed"}
                local_scheduler.adjust_behavior_from_feedback(feedback)

                after = local_scheduler.priority_scoring["weights"]
                self.assertLess(after["process_cpu"], before["process_cpu"])
                self.assertGreater(after["history_score"], before["history_score"])
                self.assertEqual(local_scheduler.adaptive_aggression, 1)
                self.assertAlmostEqual(sum(after.values()), 1.0, places=3)
                self.assertIn("adaptive_weights", feedback)

    def test_improvement_feedback_reinforces_current_scoring_strategy(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(
                scheduler_module,
                "SCORING_STATE_PATH",
                Path(tmpdir) / "scoring_state.json",
            ):
                local_scheduler = ResourceScheduler(dry_run=True)
                before = dict(local_scheduler.priority_scoring["weights"])

                feedback = {"result": "improved"}
                local_scheduler.adjust_behavior_from_feedback(feedback)

                after = local_scheduler.priority_scoring["weights"]
                self.assertGreater(after["process_cpu"], before["process_cpu"])
                self.assertGreater(after["intent_weight"], before["intent_weight"])
                self.assertAlmostEqual(sum(after.values()), 1.0, places=3)

    def test_performance_feedback_detects_improvement(self):
        scheduler = ResourceScheduler(dry_run=True)
        feedback = scheduler.evaluate_performance(
            {"cpu": 65.0, "memory": 71.0},
            {"cpu": 54.0, "memory": 67.0},
        )
        self.assertEqual(feedback["result"], "improved")
        self.assertEqual(feedback["delta"]["cpu"], -11.0)

    def test_ml_aggression_model_recommends_higher_level_for_regression(self):
        feedback = {
            "result": "regressed",
            "timestamp": "2026-03-22T21:15:00",
            "focus_app": "code",
            "before": {"cpu_total": 81.0, "focus_cpu_percent": 72.0},
            "delta": {"focus_cpu_percent": -6.0},
            "performance": {"delta": {"cpu": 9.0, "memory": 3.0}},
        }
        aggression = predict_optimal_aggression(feedback, "Coding", 88, 0, [{"result": "improved", "focus_app": "code"}])
        self.assertIn(aggression, {1, 2})

    def test_feedback_features_include_time_frequency_and_past_impact(self):
        history = [
            {
                "result": "improved",
                "timestamp": "2026-03-22T08:00:00",
                "focus_app": "code",
                "predicted_intent": "Coding",
                "performance": {"delta": {"cpu": -8.0, "memory": -2.0}},
            },
            {
                "result": "stable",
                "timestamp": "2026-03-22T10:00:00",
                "focus_app": "code",
                "predicted_intent": "Coding",
                "performance": {"delta": {"cpu": -1.0, "memory": 0.0}},
            },
            {
                "result": "regressed",
                "timestamp": "2026-03-22T19:00:00",
                "focus_app": "spotify",
                "predicted_intent": "Media",
                "performance": {"delta": {"cpu": 6.0, "memory": 2.0}},
            },
        ]
        feedback = {
            "result": "improved",
            "timestamp": "2026-03-22T09:30:00",
            "focus_app": "code",
            "predicted_intent": "Coding",
            "before": {"cpu_total": 67.0, "focus_cpu_percent": 145.0},
            "delta": {"focus_cpu_percent": 4.0},
            "performance": {"delta": {"cpu": -5.0, "memory": -1.0}},
        }

        features = _feedback_features(feedback, "Coding", 91, 1, history)

        self.assertEqual(features["time_of_day_bucket"], "morning")
        self.assertEqual(features["hour_of_day"], 9.0)
        self.assertGreater(features["app_usage_frequency"], 50.0)
        self.assertGreater(features["past_performance_impact"], 50.0)
        self.assertEqual(features["process_cpu_usage"], 100.0)
        self.assertEqual(features["system_cpu_usage"], 67.0)

    def test_feedback_history_can_update_aggression_model(self):
        history_rows = [
            {
                "result": "regressed",
                "timestamp": "2026-03-22T08:00:00",
                "focus_app": "code",
                "predicted_intent": "Coding",
                "confidence": 90,
                "previous_priority_level": "normal",
                "before": {"cpu_total": 82.0, "focus_cpu_percent": 61.0},
                "delta": {"focus_cpu_percent": -12.0},
                "performance": {"delta": {"cpu": 9.0, "memory": 2.0}},
                "adaptive_aggression": 0,
                "ml_recommended_aggression": 2,
            },
            {
                "result": "regressed",
                "timestamp": "2026-03-22T18:00:00",
                "focus_app": "steam",
                "predicted_intent": "Gaming",
                "confidence": 85,
                "previous_priority_level": "below",
                "before": {"cpu_total": 88.0, "focus_cpu_percent": 72.0},
                "delta": {"focus_cpu_percent": -8.0},
                "performance": {"delta": {"cpu": 6.0, "memory": 3.0}},
                "adaptive_aggression": 1,
                "ml_recommended_aggression": 2,
            },
            {
                "result": "improved",
                "timestamp": "2026-03-22T09:00:00",
                "focus_app": "chrome",
                "predicted_intent": "Browsing",
                "confidence": 63,
                "previous_priority_level": "idle",
                "before": {"cpu_total": 38.0, "focus_cpu_percent": 14.0},
                "delta": {"focus_cpu_percent": 2.0},
                "performance": {"delta": {"cpu": -5.0, "memory": -1.0}},
                "adaptive_aggression": 2,
                "ml_recommended_aggression": 0,
            },
            {
                "result": "stable",
                "timestamp": "2026-03-22T14:00:00",
                "focus_app": "zoom",
                "predicted_intent": "Meeting",
                "confidence": 78,
                "previous_priority_level": "below",
                "before": {"cpu_total": 51.0, "focus_cpu_percent": 33.0},
                "delta": {"focus_cpu_percent": 0.0},
                "performance": {"delta": {"cpu": 0.5, "memory": 0.0}},
                "adaptive_aggression": 1,
                "ml_recommended_aggression": 1,
            },
        ]

        result = update_model_from_history(history_rows)

        self.assertTrue(result["updated"])
        self.assertGreaterEqual(result["history_rows"], 4)

    def test_scheduler_consumes_intelligence_recommendations(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.apply_intelligence(
            {
                "recommendations": {
                    "focus_mode": True,
                    "zero_lag": True,
                    "adaptive_aggression": 2,
                }
            }
        )
        self.assertTrue(scheduler.focus_mode_enabled)
        self.assertTrue(scheduler.zero_lag_enabled)
        self.assertEqual(scheduler.adaptive_aggression, 2)

    def test_focus_target_overrides_effective_intent(self):
        scheduler = ResourceScheduler(dry_run=True)

        effective = scheduler.resolve_effective_intent(
            "Browsing",
            {"focus_target_app": "zoom", "priority_apps": []},
        )

        self.assertEqual(effective, "Meeting")

    def test_focus_mode_prioritizes_saved_focus_target(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.focus_mode_enabled = True
        snapshot = {
            "active_window": "Mail",
            "top_procs": [],
        }
        processes = {
            101: {"name": "cursor", "nice": 0},
            102: {"name": "spotify", "nice": 0},
        }

        with patch.object(scheduler, "_set_priority", side_effect=lambda pid, name, level, current_nice, reason=None: {
            "pid": pid,
            "name": name,
            "message": f"{name}:{level}",
            "requested_level": level,
            "reason": reason,
        }) as mock_priority, patch.object(scheduler, "_set_cpu_limit", return_value=None), patch.object(
            scheduler,
            "_set_ram_limit_action",
            return_value=None,
        ):
            actions = scheduler._apply_focus_mode(
                snapshot,
                "Coding",
                processes,
                {"focus_target_app": "cursor", "priority_apps": []},
            )

        self.assertTrue(any(item["name"] == "cursor" and item["requested_level"] == "high" for item in actions))
        prioritized_pids = [call.args[0] for call in mock_priority.call_args_list]
        self.assertIn(101, prioritized_pids)

    def test_zero_lag_does_not_suspend_saved_focus_target(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.zero_lag_enabled = True
        snapshot = {
            "active_window": "Mail",
        }
        processes = {
            201: {"name": "chrome"},
            202: {"name": "spotify"},
        }

        with patch.object(scheduler, "_suspend_process", side_effect=lambda pid, name, reason=None: {
            "pid": pid,
            "name": name,
            "message": f"suspend:{name}",
        }) as mock_suspend, patch.object(scheduler, "_resume_process", return_value=None):
            actions = scheduler._apply_zero_lag(
                snapshot,
                "Gaming",
                processes,
                {"focus_target_app": "chrome", "priority_apps": []},
            )

        suspended_names = [item["name"] for item in actions]
        self.assertNotIn("chrome", suspended_names)
        self.assertIn("spotify", suspended_names)
        suspended_pids = [call.args[0] for call in mock_suspend.call_args_list]
        self.assertNotIn(201, suspended_pids)

    def test_stability_assessment_marks_high_risk_snapshot(self):
        scheduler = ResourceScheduler(dry_run=True)
        assessment = scheduler.assess_stability(
            {
                "cpu_total": 96.0,
                "ram_percent": 93.0,
                "ram_available_mb": 320.0,
                "cpu_temp": 88.0,
                "active_window": "Unknown",
            }
        )
        self.assertEqual(assessment["risk"], "high")
        self.assertFalse(assessment["allow_zero_lag_suspend"])
        self.assertLessEqual(assessment["max_actions"], 4)

    def test_zero_lag_pauses_when_stability_guard_disallows_suspends(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.zero_lag_enabled = True
        scheduler.suspended_processes = {41: "chrome"}

        with patch.object(scheduler, "_resume_zero_lag_processes", return_value=[{"name": "chrome", "message": "resumed"}]) as mock_resume:
            actions = scheduler._apply_zero_lag(
                {"active_window": "Unknown"},
                "Gaming",
                {41: {"name": "chrome"}},
                {},
                3,
                {"allow_zero_lag_suspend": False, "max_zero_lag_suspends": 0},
            )

        self.assertEqual(actions[0]["name"], "chrome")
        mock_resume.assert_called_once()

    def test_zero_lag_supports_coding_background_pause_targets(self):
        scheduler = ResourceScheduler(dry_run=True)
        self.assertTrue(scheduler._should_suspend_for_zero_lag("spotify", "Coding"))
        self.assertTrue(scheduler._should_suspend_for_zero_lag("steam", "Coding"))
        self.assertFalse(scheduler._should_suspend_for_zero_lag("code", "Coding"))

    def test_scoring_config_loads_into_scheduler(self):
        scheduler = ResourceScheduler(dry_run=True)
        self.assertIn("weights", scheduler.priority_scoring)
        self.assertIn("thresholds", scheduler.priority_scoring)
        self.assertGreater(scheduler.priority_scoring["weights"]["process_cpu"], 0.0)

    def test_scheduler_uses_ml_alignment_before_static_rules(self):
        scheduler = ResourceScheduler(dry_run=True)

        meeting_score = scheduler._intent_weight_score(
            {"name": "zoom", "cpu": 8.0},
            {"intent": "Meeting", "confidence": 91},
        )
        coding_score = scheduler._intent_weight_score(
            {"name": "zoom", "cpu": 8.0},
            {"intent": "Coding", "confidence": 91},
        )

        self.assertGreater(meeting_score, coding_score)
        self.assertGreaterEqual(meeting_score, 70.0)

    def test_scheduler_assigns_ml_priority_lane_before_rules(self):
        scheduler = ResourceScheduler(dry_run=True)
        scheduler.last_intelligence = {
            "signals": {
                "ml_scores": {
                    "Meeting": 94,
                    "Browsing": 12,
                }
            }
        }
        snapshot = {
            "cpu_total": 32.0,
            "ram_percent": 41.0,
            "gpu_percent": 0.0,
            "active_window": "Weekly Sync - Zoom",
            "all_procs": {
                1: {"name": "zoom", "cpu": 18.0, "ram_mb": 320.0, "nice": 0},
                2: {"name": "chrome", "cpu": 12.0, "ram_mb": 450.0, "nice": 0},
            },
        }

        scheduler.apply(snapshot, "Meeting", 91)

        ranked = {item["name"]: item for item in scheduler.last_ranked_processes}
        self.assertEqual(ranked["zoom"]["source"], "ml rank")
        self.assertIn(ranked["zoom"]["base_level"], {"high", "above", "normal"})


if __name__ == "__main__":
    unittest.main()
