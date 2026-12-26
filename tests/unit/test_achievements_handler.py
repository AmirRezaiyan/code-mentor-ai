import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from asgiref.sync import sync_to_async

from tests import support
from bot.handlers import achievements
from bot.models import BotUser


class FakeMessage:
    def __init__(self, user_id=None):
        self.from_user = SimpleNamespace(id=user_id) if user_id is not None else None
        self.answers = []
        self.edits = []

    async def answer(self, text, **kwargs):
        self.answers.append((text, kwargs))

    async def edit_text(self, text, **kwargs):
        self.edits.append((text, kwargs))


class FakeCallback:
    def __init__(self, user_id, message, data):
        self.from_user = SimpleNamespace(id=user_id)
        self.message = message
        self.data = data
        self.answers = []

    async def answer(self, text=None, **kwargs):
        self.answers.append((text, kwargs))


class AchievementHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.telegram_id = 730000000 + uuid4().int % 100000000
        await sync_to_async(BotUser.objects.create)(
            telegram_id=self.telegram_id,
            username="achievement-user",
            primary_language="Python",
        )

    async def test_achievements_handler_shows_awards_and_menu(self):
        message = FakeMessage(self.telegram_id)

        await achievements.achievements_handler(message)

        self.assertEqual(len(message.answers), 1)
        rendered, options = message.answers[0]
        self.assertIn("دستاوردهای من", rendered)
        self.assertEqual(options["parse_mode"], "HTML")
        self.assertIsNotNone(options["reply_markup"])

    async def test_leaderboard_is_visible_without_joining(self):
        message = FakeMessage(self.telegram_id)

        await achievements.leaderboard_handler(message)

        user = await sync_to_async(BotUser.objects.get)(telegram_id=self.telegram_id)
        self.assertFalse(user.leaderboard_opt_in)
        self.assertEqual(len(message.answers), 1)
        rendered, options = message.answers[0]
        self.assertIn("حساب تو فعلاً در جدول نمایش داده نمی‌شود", rendered)
        self.assertEqual(options["parse_mode"], "HTML")
        self.assertIsNotNone(options["reply_markup"])

    async def test_join_callback_explicitly_opts_user_in_and_refreshes_board(self):
        message = FakeMessage(self.telegram_id)
        query = FakeCallback(self.telegram_id, message, "leaderboard:join:all")

        await achievements.leaderboard_callback(query)

        user = await sync_to_async(BotUser.objects.get)(telegram_id=self.telegram_id)
        self.assertTrue(user.leaderboard_opt_in)
        self.assertEqual(len(message.edits), 1)
        self.assertIn("رتبهٔ تو: ۱", message.edits[0][0])
        self.assertIn("نام کاربری تلگرامت در جدول نمایش داده می‌شود", message.edits[0][0])
        self.assertEqual(len(query.answers), 1)

    async def test_leave_callback_hides_user_immediately(self):
        await sync_to_async(BotUser.objects.filter(telegram_id=self.telegram_id).update)(
            leaderboard_opt_in=True
        )
        message = FakeMessage(self.telegram_id)
        query = FakeCallback(self.telegram_id, message, "leaderboard:leave:30d")

        await achievements.leaderboard_callback(query)

        user = await sync_to_async(BotUser.objects.get)(telegram_id=self.telegram_id)
        self.assertFalse(user.leaderboard_opt_in)
        self.assertEqual(len(message.edits), 1)
        self.assertIn("حساب تو فعلاً در جدول نمایش داده نمی‌شود", message.edits[0][0])
        self.assertIn("۳۰ روز اخیر", message.edits[0][0])

    async def test_invalid_callback_cannot_change_leaderboard_visibility(self):
        message = FakeMessage(self.telegram_id)
        query = FakeCallback(self.telegram_id, message, "leaderboard:join:week")

        await achievements.leaderboard_callback(query)

        user = await sync_to_async(BotUser.objects.get)(telegram_id=self.telegram_id)
        self.assertFalse(user.leaderboard_opt_in)
        self.assertEqual(message.edits, [])
        self.assertTrue(query.answers[0][1].get("show_alert"))

    async def test_missing_identity_is_handled_for_both_features(self):
        message = FakeMessage()
        await achievements.achievements_handler(message)
        self.assertIn("اطلاعات حساب", message.answers[0][0])

        message = FakeMessage()
        await achievements.leaderboard_handler(message)
        self.assertIn("اطلاعات حساب", message.answers[0][0])

    async def test_achievement_database_failure_returns_safe_message(self):
        message = FakeMessage(self.telegram_id)
        with patch.object(
            achievements,
            "synchronize_achievements_sync",
            side_effect=RuntimeError("database unavailable"),
        ):
            await achievements.achievements_handler(message)

        self.assertIn("دستاوردها آماده نشدند", message.answers[0][0])
        self.assertNotIn("database unavailable", message.answers[0][0])


if __name__ == "__main__":
    unittest.main()
