import unittest
from datetime import datetime, timedelta, timezone

from bot.adaptive_difficulty import (
    adjustment_cooldown_elapsed,
    choose_difficulty_adjustment,
    score_challenge_result,
)


class AdaptiveDifficultyPolicyTests(unittest.TestCase):
    def choose(self, current, scores):
        return choose_difficulty_adjustment(
            current,
            scores,
            window_size=5,
            minimum_evaluations=3,
            increase_threshold=0.8,
            decrease_threshold=0.35,
        )

    def test_insufficient_evaluations_do_not_adjust(self):
        self.assertIsNone(self.choose("medium", [1.0, 1.0]))

    def test_consistent_first_try_successes_increase_one_level(self):
        self.assertEqual(self.choose("medium", [1.0, 1.0, 1.0]), "hard")

    def test_repeated_failures_decrease_one_level(self):
        self.assertEqual(self.choose("medium", [0.0, 0.0, 0.0]), "easy")

    def test_mixed_performance_maintains_level(self):
        self.assertIsNone(self.choose("medium", [1.0, 0.0, 1.0]))

    def test_adjustment_respects_level_boundaries(self):
        self.assertIsNone(self.choose("hard", [1.0, 1.0, 1.0]))
        self.assertIsNone(self.choose("easy", [0.0, 0.0, 0.0]))

    def test_success_after_retries_has_lower_weight(self):
        self.assertEqual(score_challenge_result(True, 1), 1.0)
        self.assertEqual(score_challenge_result(True, 2), 0.5)
        self.assertEqual(score_challenge_result(False, 4), 0.0)

    def test_increase_and_decrease_thresholds_are_inclusive(self):
        self.assertEqual(self.choose("medium", [1.0, 1.0, 1.0, 1.0, 0.0]), "hard")
        self.assertEqual(self.choose("medium", [1.0, 0.5, 0.25, 0.0, 0.0]), "easy")

    def test_only_the_configured_recent_window_is_considered(self):
        result = choose_difficulty_adjustment(
            "medium",
            [1.0, 1.0, 1.0, 0.0, 0.0],
            window_size=3,
            minimum_evaluations=3,
            increase_threshold=0.8,
            decrease_threshold=0.35,
        )
        self.assertEqual(result, "hard")

    def test_cooldown_prevents_frequent_adjustments(self):
        now = datetime(2026, 11, 30, tzinfo=timezone.utc)
        self.assertFalse(adjustment_cooldown_elapsed(now - timedelta(days=6), now, 7))
        self.assertTrue(adjustment_cooldown_elapsed(now - timedelta(days=7), now, 7))


if __name__ == "__main__":
    unittest.main()