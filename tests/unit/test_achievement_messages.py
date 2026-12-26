import unittest
from datetime import datetime, timezone

from bot.ui.messages import (
    MAX_MESSAGE_LENGTH,
    format_achievements_report,
    format_leaderboard,
)


class AchievementMessageTests(unittest.TestCase):
    def test_achievement_report_renders_new_awards_and_safe_progress(self):
        report = {
            "unlocked_count": 1,
            "total_count": 15,
            "newly_unlocked": ["first_challenge"],
            "items": [
                {
                    "key": "first_challenge",
                    "title": "<First step>",
                    "description": "Completed the first challenge.",
                    "icon": "🌱",
                    "category": "practice",
                    "current": 1,
                    "target": 1,
                    "progress_percent": 100,
                    "unlocked": True,
                    "earned_at": datetime(2026, 12, 26, tzinfo=timezone.utc),
                    "newly_unlocked": True,
                },
                {
                    "key": "streak_7",
                    "title": "<One week>",
                    "description": "Complete seven consecutive challenges.",
                    "icon": "📅",
                    "category": "consistency",
                    "current": 3,
                    "target": 7,
                    "progress_percent": 42,
                    "unlocked": False,
                    "earned_at": None,
                    "newly_unlocked": False,
                },
            ],
        }

        rendered = format_achievements_report(report)

        self.assertIn("دستاوردهای بازشده: ۱ از ۱۵", rendered)
        self.assertIn("تازه به دست آمده", rendered)
        self.assertIn("&lt;First step&gt;", rendered)
        self.assertIn("۳ از ۷", rendered)
        self.assertIn("/leaderboard", rendered)
        self.assertNotIn("<First step>", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)

    def test_empty_achievement_report_is_encouraging_without_fake_awards(self):
        rendered = format_achievements_report({
            "unlocked_count": 0,
            "total_count": 15,
            "items": [],
            "newly_unlocked": [],
        })
        self.assertIn("هنوز دستاوردی باز نکرده‌ای", rendered)
        self.assertIn("۰ از ۱۵", rendered)
        self.assertIn("\n", rendered)
        self.assertNotIn(r"\n", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)

    def test_missing_user_receives_onboarding_instruction(self):
        self.assertIn("/start", format_achievements_report(None))


class LeaderboardMessageTests(unittest.TestCase):
    def test_leaderboard_escapes_usernames_and_explains_opt_in(self):
        rendered = format_leaderboard({
            "period": "30d",
            "participant_count": 1,
            "entries": [
                {
                    "rank": 1,
                    "username": "<learner>",
                    "points": 100,
                    "completed_challenges": 10,
                }
            ],
            "is_opted_in": False,
            "my_rank": None,
            "my_points": None,
        })

        self.assertIn("۳۰ روز اخیر", rendered)
        self.assertIn("&lt;learner&gt;", rendered)
        self.assertIn("حساب تو فعلاً در جدول نمایش داده نمی‌شود", rendered)
        self.assertNotIn("<learner>", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)

    def test_opted_in_user_sees_own_rank_and_points(self):
        rendered = format_leaderboard({
            "period": "all",
            "participant_count": 12,
            "entries": [],
            "is_opted_in": True,
            "my_rank": 12,
            "my_points": 50,
        })
        self.assertIn("رتبهٔ تو: ۱۲", rendered)
        self.assertIn("امتیاز تو: ۵۰", rendered)
        self.assertIn("می‌توانی از جدول خارج شوی", rendered)

    def test_empty_board_never_discloses_private_user_identifiers(self):
        rendered = format_leaderboard({
            "period": "all",
            "participant_count": 0,
            "entries": [],
            "is_opted_in": False,
        })
        self.assertIn("هنوز کسی", rendered)
        self.assertIn("\n", rendered)
        self.assertNotIn(r"\n", rendered)
        self.assertNotIn("telegram_id", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)


if __name__ == "__main__":
    unittest.main()
