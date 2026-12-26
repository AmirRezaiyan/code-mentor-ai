import unittest
from datetime import timedelta
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone

from tests import support
from bot.models import (
    BotUser,
    ChallengeAttempt,
    DailyChallenge,
    LearningRoadmap,
    LearningSkill,
    ProcessedSubmissionEvent,
    RoadmapNode,
    SkillReviewRun,
    UserAchievement,
    UserProject,
    UserSkillProgress,
)
from bot.services.achievements_service import (
    ACHIEVEMENTS,
    get_leaderboard_sync,
    set_leaderboard_opt_in_sync,
    synchronize_achievements_sync,
)


class AchievementsServiceTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.user = self._user("learner")

    def _user(self, username):
        return BotUser.objects.create(
            telegram_id=700000000 + uuid4().int % 100000000,
            username=username,
            primary_language="Python",
        )

    def _attempts(self, user, count, *, offset=0):
        for index in range(count):
            day = self.today - timedelta(days=offset + index)
            ChallengeAttempt.objects.create(
                user=user,
                date=day,
                challenge_key=f"challenge-{index}-{offset}",
            )

    def _accepted_events(self, user, count):
        for index in range(count):
            day = self.today - timedelta(days=index)
            challenge = DailyChallenge.objects.create(
                user=user,
                date=day,
                title=f"Challenge {index}",
            )
            ProcessedSubmissionEvent.objects.create(
                challenge=challenge,
                chat_id=user.telegram_id,
                message_id=index + 1,
                was_successful=True,
            )

    def test_existing_learning_history_unlocks_multiple_achievements_once(self):
        self._attempts(self.user, 10)
        self._accepted_events(self.user, 10)

        for index in range(3):
            skill = LearningSkill.objects.create(
                key=f"achievement-skill-{self.user.pk}-{index}",
                name=f"Skill {index}",
                category="testing",
            )
            UserSkillProgress.objects.create(
                user=self.user,
                skill=skill,
                mastery_score=0.7,
                weakness_score=0.3,
                assessment_count=1,
            )

        roadmap = LearningRoadmap.objects.create(
            user=self.user,
            target_role="Backend developer",
            template_key="achievement-test",
            template_version=1,
        )
        for index in range(3):
            RoadmapNode.objects.create(
                roadmap=roadmap,
                node_key=f"node-{index}",
                title=f"Node {index}",
                position=index + 1,
                status="completed",
                completed_at=timezone.now() - timedelta(days=1),
            )

        UserProject.objects.create(
            user=self.user,
            template_key="achievement-project",
            template_version=1,
            title="Completed project",
            description="A completed learning project",
            language="Python",
            status="completed",
            completed_at=timezone.now(),
        )
        SkillReviewRun.objects.create(
            user=self.user,
            status="completed",
            review_plan=[],
            answers={
                str(index): {
                    "skill_key": "testing",
                    "question_id": f"question-{index}",
                    "answer": "a",
                    "correct": index < 10,
                }
                for index in range(11)
            },
        )
        # Correct answers are persisted immediately, even before a review queue
        # is completed or if the learner later cancels it.
        SkillReviewRun.objects.create(
            user=self.user,
            status="active",
            review_plan=[],
            answers={
                "0": {
                    "skill_key": "testing",
                    "question_id": "in_progress-question",
                    "answer": "a",
                    "correct": True,
                }
            },
        )

        report = synchronize_achievements_sync(self.user.telegram_id)
        keys = {item["key"] for item in report["items"] if item["unlocked"]}

        self.assertEqual(report["metrics"]["completed_challenges"], 10)
        self.assertEqual(report["metrics"]["best_streak"], 10)
        self.assertEqual(report["metrics"]["current_streak"], 10)
        self.assertEqual(report["metrics"]["accepted_submissions"], 10)
        self.assertEqual(report["metrics"]["assessed_skills"], 3)
        self.assertEqual(report["metrics"]["completed_roadmap_nodes"], 3)
        self.assertEqual(report["metrics"]["completed_projects"], 1)
        self.assertEqual(report["metrics"]["correct_review_answers"], 11)
        self.assertTrue({
            "first_challenge",
            "challenges_10",
            "streak_3",
            "streak_7",
            "accepted_10",
            "skills_3",
            "roadmap_3",
            "project_1",
            "recall_10",
        }.issubset(keys))
        self.assertNotIn("challenges_25", keys)
        self.assertEqual(report["unlocked_count"], len(keys))
        self.assertEqual(report["total_count"], len(ACHIEVEMENTS))

        persisted_count = UserAchievement.objects.filter(user=self.user).count()
        first_award = UserAchievement.objects.get(
            user=self.user,
            achievement_key="first_challenge",
        )
        original_earned_at = first_award.earned_at
        second_report = synchronize_achievements_sync(self.user.telegram_id)
        first_award.refresh_from_db()

        self.assertEqual(second_report["newly_unlocked"], [])
        self.assertEqual(UserAchievement.objects.filter(user=self.user).count(), persisted_count)
        self.assertEqual(first_award.earned_at, original_earned_at)
        self.assertEqual(first_award.progress_snapshot["threshold"], 1)

    def test_best_streak_is_historical_even_when_current_streak_is_shorter(self):
        self._attempts(self.user, 3, offset=5)
        ChallengeAttempt.objects.create(
            user=self.user,
            date=self.today,
            challenge_key="today-only",
        )

        report = synchronize_achievements_sync(self.user.telegram_id)
        unlocked = {item["key"] for item in report["items"] if item["unlocked"]}

        self.assertEqual(report["metrics"]["best_streak"], 3)
        self.assertEqual(report["metrics"]["current_streak"], 1)
        self.assertIn("streak_3", unlocked)
        self.assertNotIn("streak_7", unlocked)

    def test_missed_day_breaks_streak_without_removing_historical_best(self):
        ChallengeAttempt.objects.create(
            user=self.user,
            date=self.today,
            challenge_key="today",
        )
        ChallengeAttempt.objects.create(
            user=self.user,
            date=self.today - timedelta(days=1),
            challenge_key="yesterday",
        )
        ChallengeAttempt.objects.create(
            user=self.user,
            date=self.today - timedelta(days=3),
            challenge_key="three-days-ago",
        )
        ChallengeAttempt.objects.create(
            user=self.user,
            date=self.today - timedelta(days=4),
            challenge_key="four-days-ago",
        )

        report = synchronize_achievements_sync(self.user.telegram_id)

        self.assertEqual(report["metrics"]["best_streak"], 2)
        self.assertEqual(report["metrics"]["current_streak"], 2)

    def test_awards_are_permanent_after_the_underlying_history_changes(self):
        ChallengeAttempt.objects.create(
            user=self.user,
            date=self.today,
            challenge_key="first",
        )
        before = synchronize_achievements_sync(self.user.telegram_id)
        self.assertIn("first_challenge", before["newly_unlocked"])

        ChallengeAttempt.objects.filter(user=self.user).delete()
        after = synchronize_achievements_sync(self.user.telegram_id)
        first = next(item for item in after["items"] if item["key"] == "first_challenge")

        self.assertTrue(first["unlocked"])
        self.assertEqual(after["metrics"]["completed_challenges"], 0)
        self.assertEqual(after["newly_unlocked"], [])

    def test_missing_user_returns_none(self):
        self.assertIsNone(synchronize_achievements_sync(999999999))


class LeaderboardServiceTests(TestCase):
    def setUp(self):
        # The repository's shared in-memory test database is also used by
        # IsolatedAsyncioTestCase suites, which do not wrap tests in transactions.
        # Temporarily clear leftover opt-ins so each leaderboard test has a
        # deterministic participant set; Django TestCase rolls this back.
        BotUser.objects.filter(leaderboard_opt_in=True).update(leaderboard_opt_in=False)
        self.today = timezone.localdate()
        self.owner = self._user("owner")
        self.first = self._user("first")
        self.second = self._user("second")
        self.private = self._user("private")

    def _user(self, username):
        return BotUser.objects.create(
            telegram_id=710000000 + uuid4().int % 100000000,
            username=username,
            primary_language="Python",
        )

    def _attempts(self, user, dates):
        for index, day in enumerate(dates):
            ChallengeAttempt.objects.create(
                user=user,
                date=day,
                challenge_key=f"{user.pk}-{index}",
            )

    def test_leaderboard_excludes_everyone_who_has_not_explicitly_opted_in(self):
        self._attempts(self.first, [self.today - timedelta(days=index) for index in range(8)])
        self._attempts(self.second, [self.today - timedelta(days=index) for index in range(5)])
        self._attempts(self.private, [self.today - timedelta(days=index) for index in range(12)])

        set_leaderboard_opt_in_sync(self.first.telegram_id, True)
        set_leaderboard_opt_in_sync(self.second.telegram_id, True)

        report = get_leaderboard_sync(self.private.telegram_id, today=self.today)
        names = [entry["username"] for entry in report["entries"]]

        self.assertFalse(report["is_opted_in"])
        self.assertEqual(report["participant_count"], 2)
        self.assertEqual(names, ["first", "second"])
        self.assertNotIn("private", names)
        self.assertIsNone(report["my_rank"])
        self.assertIsNone(report["my_points"])
        self.assertEqual(report["entries"][0]["points"], 80)
        self.assertEqual(report["entries"][0]["completed_challenges"], 8)

    def test_opted_in_user_gets_rank_and_can_be_removed_immediately(self):
        self._attempts(self.first, [self.today - timedelta(days=index) for index in range(3)])
        self._attempts(self.second, [self.today - timedelta(days=index) for index in range(5)])
        set_leaderboard_opt_in_sync(self.first.telegram_id, True)
        set_leaderboard_opt_in_sync(self.second.telegram_id, True)

        before = get_leaderboard_sync(self.first.telegram_id, today=self.today)
        self.assertTrue(before["is_opted_in"])
        self.assertEqual(before["my_rank"], 2)
        self.assertEqual(before["my_points"], 30)

        self.assertFalse(set_leaderboard_opt_in_sync(self.first.telegram_id, False))
        after = get_leaderboard_sync(self.first.telegram_id, today=self.today)
        self.assertFalse(after["is_opted_in"])
        self.assertNotIn("first", [entry["username"] for entry in after["entries"]])
        self.assertIsNone(after["my_rank"])

    def test_thirty_day_board_excludes_older_challenges(self):
        self._attempts(
            self.first,
            [self.today - timedelta(days=index) for index in range(35)],
        )
        self._attempts(
            self.second,
            [self.today - timedelta(days=index) for index in range(5)],
        )
        set_leaderboard_opt_in_sync(self.first.telegram_id, True)
        set_leaderboard_opt_in_sync(self.second.telegram_id, True)

        all_time = get_leaderboard_sync(self.first.telegram_id, period="all", today=self.today)
        recent = get_leaderboard_sync(self.first.telegram_id, period="30d", today=self.today)

        self.assertEqual(all_time["my_points"], 350)
        self.assertEqual(recent["my_points"], 300)
        self.assertEqual(recent["period_days"], 30)

    def test_user_without_username_is_shown_without_telegram_identifiers(self):
        anonymous = BotUser.objects.create(
            telegram_id=720000000 + uuid4().int % 100000000,
            username=None,
        )
        set_leaderboard_opt_in_sync(anonymous.telegram_id, True)

        report = get_leaderboard_sync(anonymous.telegram_id, today=self.today)
        self.assertEqual(report["entries"][0]["username"], "")
        self.assertNotIn("telegram_id", report["entries"][0])
        self.assertNotIn("id", report["entries"][0])

    def test_missing_user_and_invalid_inputs_are_handled(self):
        self.assertIsNone(get_leaderboard_sync(999999998))
        with self.assertRaises(ValueError):
            get_leaderboard_sync(self.owner.telegram_id, period="week")
        with self.assertRaises(ValueError):
            set_leaderboard_opt_in_sync(self.owner.telegram_id, 1)
        self.assertIsNone(set_leaderboard_opt_in_sync(999999997, True))

    def test_large_tie_set_is_ordered_deterministically_and_limited_to_ten(self):
        users = [self._user(f"member-{index}") for index in range(12)]
        for user in users:
            set_leaderboard_opt_in_sync(user.telegram_id, True)

        report = get_leaderboard_sync(self.owner.telegram_id, today=self.today)

        self.assertEqual(report["participant_count"], 12)
        self.assertEqual(len(report["entries"]), 10)
        self.assertEqual(
            [entry["rank"] for entry in report["entries"]],
            list(range(1, 11)),
        )
        self.assertEqual(
            [entry["username"] for entry in report["entries"]],
            [user.username for user in sorted(users, key=lambda item: item.pk)[:10]],
        )


if __name__ == "__main__":
    unittest.main()
