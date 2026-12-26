import unittest
from datetime import timedelta
from uuid import uuid4

from django.utils import timezone

from tests import support
from bot.models import BotUser, ChallengeAttempt, LearningPointEvent, UserAchievement
from bot.services.learning_gamification_service import (
    evaluate_achievements_sync,
    get_achievement_overview_sync,
    get_leaderboard_sync,
    record_learning_event_sync,
    set_leaderboard_visibility_sync,
)


class LearningGamificationServiceTests(unittest.TestCase):
    def setUp(self):
        suffix = uuid4().int % 100000000
        self.user = BotUser.objects.create(telegram_id=810000000 + suffix, username="learner_one")
        self.other_user = BotUser.objects.create(telegram_id=820000000 + suffix, username="learner_two")

    def test_reward_events_are_idempotent_and_unlock_achievements_once(self):
        first = record_learning_event_sync(self.user.pk, "challenge_completed", "attempt-100")
        duplicate = record_learning_event_sync(self.user.pk, "challenge_completed", "attempt-100")

        self.assertTrue(first["created"])
        self.assertEqual(first["points"], 10)
        self.assertIn("first_challenge", first["unlocked"])
        self.assertFalse(duplicate["created"])
        self.assertEqual(duplicate["points"], 0)
        self.assertEqual(LearningPointEvent.objects.filter(user=self.user, event_type="challenge_completed").count(), 1)
        self.assertEqual(UserAchievement.objects.filter(user=self.user, achievement_key="first_challenge").count(), 1)
        report = get_achievement_overview_sync(self.user.telegram_id)
        self.assertEqual(report["points"], 10)
        self.assertEqual(report["unlocked_count"], 1)

    def test_streak_achievements_use_real_consecutive_challenge_dates(self):
        today = timezone.localdate()
        for offset in range(3):
            ChallengeAttempt.objects.create(user=self.user, date=today - timedelta(days=offset), challenge_key=f"challenge-{offset}")

        unlocked = evaluate_achievements_sync(self.user.pk)

        self.assertIn("first_challenge", unlocked)
        self.assertIn("streak_3", unlocked)
        self.assertNotIn("streak_7", unlocked)

    def test_streak_does_not_count_gaps_as_consecutive_days(self):
        today = timezone.localdate()
        for offset in (0, 2, 4):
            ChallengeAttempt.objects.create(user=self.user, date=today - timedelta(days=offset), challenge_key=f"challenge-{offset}")

        unlocked = evaluate_achievements_sync(self.user.pk)

        self.assertNotIn("streak_3", unlocked)
        self.assertEqual(UserAchievement.objects.filter(user=self.user, achievement_key="streak_3").count(), 0)

    def test_public_leaderboard_requires_explicit_opt_in_and_is_user_scoped(self):
        record_learning_event_sync(self.user.pk, "challenge_completed", "attempt-a")
        record_learning_event_sync(self.other_user.pk, "challenge_completed", "attempt-b")
        record_learning_event_sync(self.other_user.pk, "challenge_completed", "attempt-c")

        private_report = get_leaderboard_sync(self.user.telegram_id, "all_time")
        self.assertEqual(private_report["entries"], [])
        self.assertFalse(private_report["leaderboard_public"])
        self.assertIsNone(private_report["my_rank"])

        self.assertTrue(set_leaderboard_visibility_sync(self.user.telegram_id, True))
        public_report = get_leaderboard_sync(self.user.telegram_id, "all_time")

        self.assertEqual(len(public_report["entries"]), 1)
        self.assertEqual(public_report["entries"][0]["name"], "@learner_one")
        self.assertEqual(public_report["entries"][0]["points"], 10)
        self.assertEqual(public_report["my_rank"], 1)
        self.assertEqual(public_report["my_points"], 10)
        self.assertFalse(BotUser.objects.get(pk=self.other_user.pk).leaderboard_public)

    def test_leaderboard_orders_by_points_and_recalculates_rank_after_opt_out(self):
        set_leaderboard_visibility_sync(self.user.telegram_id, True)
        set_leaderboard_visibility_sync(self.other_user.telegram_id, True)
        record_learning_event_sync(self.user.pk, "challenge_completed", "attempt-1")
        record_learning_event_sync(self.other_user.pk, "challenge_completed", "attempt-2")
        record_learning_event_sync(self.other_user.pk, "challenge_completed", "attempt-3")

        report = get_leaderboard_sync(self.user.telegram_id, "monthly")

        self.assertEqual(report["entries"][0]["name"], "@learner_two")
        self.assertEqual(report["entries"][0]["points"], 20)
        self.assertEqual(report["my_rank"], 2)

        set_leaderboard_visibility_sync(self.other_user.telegram_id, False)
        after_opt_out = get_leaderboard_sync(self.user.telegram_id, "monthly")
        self.assertEqual([item["name"] for item in after_opt_out["entries"]], ["@learner_one"])
        self.assertEqual(after_opt_out["my_rank"], 1)

    def test_monthly_leaderboard_excludes_older_events_but_all_time_keeps_them(self):
        record_learning_event_sync(self.user.pk, "challenge_completed", "old-attempt")
        old_event = LearningPointEvent.objects.get(user=self.user, source_key="old-attempt")
        LearningPointEvent.objects.filter(pk=old_event.pk).update(created_at=timezone.now() - timedelta(days=40))

        monthly = get_leaderboard_sync(self.user.telegram_id, "monthly")
        all_time = get_leaderboard_sync(self.user.telegram_id, "all_time")

        self.assertEqual(monthly["my_points"], 0)
        self.assertEqual(all_time["my_points"], 10)

    def test_unknown_events_and_invalid_source_keys_are_rejected(self):
        result = record_learning_event_sync(self.user.pk, "challenge_code_review", "feedback-1")
        self.assertEqual(result["points"], 3)
        with self.assertRaises(ValueError):
            record_learning_event_sync(self.user.pk, "manual_points", "admin")
        with self.assertRaises(ValueError):
            record_learning_event_sync(self.user.pk, "challenge_completed", "")
        with self.assertRaises(ValueError):
            record_learning_event_sync(self.user.pk, "challenge_completed", "x" * 121)

    def test_users_cannot_unlock_each_others_achievements(self):
        record_learning_event_sync(self.user.pk, "challenge_completed", "owned-event")
        self.assertEqual(get_achievement_overview_sync(self.other_user.telegram_id)["unlocked_count"], 0)
        self.assertEqual(UserAchievement.objects.filter(user=self.other_user).count(), 0)


if __name__ == "__main__":
    unittest.main()
