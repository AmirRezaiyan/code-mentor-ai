import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from asgiref.sync import sync_to_async

from tests import support
from bot.handlers import learning_gamification
from bot.models import BotUser


class FakeMessage:
    def __init__(self):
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


class LearningGamificationHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.telegram_id = 810000000 + uuid4().int % 100000000
        self.user = await sync_to_async(BotUser.objects.create)(
            telegram_id=self.telegram_id,
            username="test_learner",
        )

    async def test_achievements_command_returns_persisted_user_awards(self):
        from bot.services.learning_gamification_service import record_learning_event_sync
        await sync_to_async(record_learning_event_sync)(self.user.pk, "challenge_completed", "handler-attempt")
        message = FakeMessage()
        incoming = SimpleNamespace(from_user=SimpleNamespace(id=self.telegram_id), answer=message.answer)

        await learning_gamification.achievements_handler(incoming)

        self.assertEqual(len(message.answers), 1)
        self.assertIn("اولین قدم", message.answers[0][0])
        self.assertEqual(message.answers[0][1]["parse_mode"], "HTML")

    async def test_leaderboard_command_is_private_until_user_opts_in(self):
        message = FakeMessage()
        incoming = SimpleNamespace(
            from_user=SimpleNamespace(id=self.telegram_id),
            answer=message.answer,
            edit_text=message.edit_text,
        )

        await learning_gamification.leaderboard_handler(incoming)

        self.assertEqual(len(message.answers), 1)
        self.assertIn("نام تو فعلاً در جدول نمایش داده نمی‌شود", message.answers[0][0])
        self.assertFalse(await sync_to_async(lambda: BotUser.objects.get(pk=self.user.pk).leaderboard_public)())

    async def test_visibility_callback_changes_only_the_calling_users_setting(self):
        other = await sync_to_async(BotUser.objects.create)(
            telegram_id=self.telegram_id + 100000001,
            username="other",
        )
        message = FakeMessage()
        query = FakeCallback(self.telegram_id, message, "gamify:visibility:on:monthly")

        await learning_gamification.leaderboard_visibility_callback(query)

        self.user.refresh_from_db()
        other.refresh_from_db()
        self.assertTrue(self.user.leaderboard_public)
        self.assertFalse(other.leaderboard_public)
        self.assertEqual(query.answers[0][0], "نمایش عمومی فعال شد.")
        self.assertEqual(len(message.edits), 1)

    async def test_invalid_visibility_callback_does_not_change_profile(self):
        query = FakeCallback(self.telegram_id, FakeMessage(), "gamify:visibility:on:invalid")

        await learning_gamification.leaderboard_visibility_callback(query)

        self.user.refresh_from_db()
        self.assertFalse(self.user.leaderboard_public)
        self.assertTrue(query.answers[0][1]["show_alert"])

    async def test_period_callback_switches_to_all_time(self):
        from bot.services.learning_gamification_service import record_learning_event_sync
        await sync_to_async(record_learning_event_sync)(self.user.pk, "challenge_completed", "period-attempt")
        message = FakeMessage()
        query = FakeCallback(self.telegram_id, message, "gamify:period:all_time")

        await learning_gamification.leaderboard_period_callback(query)

        self.assertEqual(len(message.edits), 1)
        self.assertIn("همهٔ زمان‌ها", message.edits[0][0])
        self.assertEqual(query.answers, [(None, {})])


if __name__ == "__main__":
    unittest.main()
