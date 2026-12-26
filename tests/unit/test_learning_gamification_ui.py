import unittest

from bot.ui.messages import (
    MAX_MESSAGE_LENGTH,
    format_achievement_overview,
    format_learning_leaderboard,
)


class LearningGamificationMessageTests(unittest.TestCase):
    def test_achievement_message_shows_unlocked_and_next_goals_with_safe_html(self):
        report = {
            "points": 125,
            "unlocked_count": 1,
            "total_count": 14,
            "achievements": [
                {"key": "first_challenge", "title": "<First step>", "description": "Completed the first challenge.", "icon": "🌱", "unlocked": True, "unlocked_at": None, "progress": 1, "threshold": 1},
                {"key": "challenge_10", "title": "<Ten challenges>", "description": "Complete more challenges.", "icon": "🎯", "unlocked": False, "progress": 3, "threshold": 10},
            ],
        }
        rendered = format_achievement_overview(report)
        self.assertIn("امتیاز کل: <b>۱۲۵</b>", rendered)
        self.assertIn("&lt;First step&gt;", rendered)
        self.assertIn("&lt;Ten challenges&gt;", rendered)
        self.assertIn("۳/۱۰", rendered)
        self.assertNotIn("<First step>", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)

    def test_leaderboard_message_respects_public_visibility_and_escapes_names(self):
        report = {
            "period_label": "این ماه",
            "entries": [
                {"rank": 1, "name": "<learner>", "points": 50, "is_self": True},
                {"rank": 2, "name": "another_user", "points": 30, "is_self": False},
            ],
            "my_points": 50,
            "my_rank": 1,
            "leaderboard_public": True,
            "total_public": 2,
        }
        rendered = format_learning_leaderboard(report)
        self.assertIn("&lt;learner&gt;", rendered)
        self.assertIn("رتبهٔ فعلی تو: ۱", rendered)
        self.assertIn("← تو", rendered)
        self.assertNotIn("<learner>", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)

    def test_private_leaderboard_copy_does_not_claim_user_is_public(self):
        rendered = format_learning_leaderboard({
            "period_label": "همهٔ زمان‌ها",
            "entries": [],
            "my_points": 0,
            "my_rank": None,
            "leaderboard_public": False,
            "total_public": 0,
        })
        self.assertIn("نام تو فعلاً در جدول نمایش داده نمی‌شود", rendered)
        self.assertIn("هنوز کسی برای نمایش عمومی", rendered)
        self.assertLess(len(rendered), MAX_MESSAGE_LENGTH)

    def test_missing_user_prompts_registration(self):
        self.assertIn("/start", format_achievement_overview(None))
        self.assertIn("/start", format_learning_leaderboard(None))


if __name__ == "__main__":
    unittest.main()
