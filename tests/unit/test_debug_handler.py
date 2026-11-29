import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from tests import support
from bot.handlers import debug


class FakeMessage:
    def __init__(self, user_id=None, text="/debug"):
        self.from_user = SimpleNamespace(id=user_id) if user_id is not None else None
        self.text = text
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)


class DebugHandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sync_patch = patch.object(debug, "sync_to_async", self._sync_to_async)
        self.sync_patch.start()
        self.addCleanup(self.sync_patch.stop)

    @staticmethod
    def _sync_to_async(func, **kwargs):
        async def run(*args, **inner_kwargs):
            return func(*args, **inner_kwargs)
        return run

    async def test_allowlisted_user_can_open_debug_command(self):
        user = SimpleNamespace(telegram_id=101, debug_mode=False)
        lookup = patch.object(debug.BotUser.objects, "get_or_create", return_value=(user, True))
        lookup_mock = lookup.start()
        self.addCleanup(lookup.stop)
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            message = FakeMessage(101)
            await debug.debug_command(message)

        lookup_mock.assert_called_once()
        self.assertIn("حالت دیباگ", message.answers[0])

    async def test_non_allowlisted_user_cannot_open_debug_command(self):
        lookup = patch.object(debug.BotUser.objects, "get_or_create")
        lookup_mock = lookup.start()
        self.addCleanup(lookup.stop)
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            message = FakeMessage(202)
            await debug.debug_command(message)

        lookup_mock.assert_not_called()
        self.assertIn("دسترسی", message.answers[0])

    async def test_non_allowlisted_callback_is_rejected_before_database_access(self):
        query = SimpleNamespace(
            from_user=SimpleNamespace(id=202), data="debug:on", answer=AsyncMock(),
            message=SimpleNamespace(edit_text=AsyncMock()),
        )
        lookup = patch.object(debug.BotUser.objects, "filter")
        lookup_mock = lookup.start()
        self.addCleanup(lookup.stop)
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            await debug.debug_callback(query)

        lookup_mock.assert_not_called()
        query.answer.assert_awaited_once()
        query.message.edit_text.assert_not_awaited()

    async def test_allowed_callback_without_original_message_is_acknowledged(self):
        query = SimpleNamespace(
            from_user=SimpleNamespace(id=101), data="debug:on", answer=AsyncMock(), message=None
        )
        lookup = patch.object(debug.BotUser.objects, "filter")
        lookup_mock = lookup.start()
        self.addCleanup(lookup.stop)
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            await debug.debug_callback(query)

        query.answer.assert_awaited_once()
        self.assertTrue(query.answer.await_args.kwargs["show_alert"])
        lookup_mock.assert_not_called()

    async def test_allowlisted_callback_updates_debug_mode(self):
        user = SimpleNamespace(telegram_id=101)
        query_set = Mock()
        query_set.first.return_value = user
        query_set.update.return_value = 1
        lookup = patch.object(debug.BotUser.objects, "filter", return_value=query_set)
        lookup_mock = lookup.start()
        self.addCleanup(lookup.stop)
        query = SimpleNamespace(
            from_user=SimpleNamespace(id=101), data="debug:on", answer=AsyncMock(),
            message=SimpleNamespace(edit_text=AsyncMock()),
        )
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            await debug.debug_callback(query)

        self.assertEqual(lookup_mock.call_count, 2)
        query_set.update.assert_called_once_with(debug_mode=True)
        query.message.edit_text.assert_awaited_once()
        query.answer.assert_awaited_once()

    async def test_non_allowlisted_message_never_reaches_debug_listener(self):
        message = FakeMessage(202, "def dangerous():\n    return 1")
        lookup = patch.object(debug.BotUser.objects, "filter")
        lookup_mock = lookup.start()
        ai = patch.object(debug, "debug_code_prompt", AsyncMock())
        ai_mock = ai.start()
        self.addCleanup(lookup.stop)
        self.addCleanup(ai.stop)
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            await debug.debug_message_listener(message)

        lookup_mock.assert_not_called()
        ai_mock.assert_not_awaited()
        self.assertEqual(message.answers, [])

    async def test_missing_from_user_is_denied_without_crashing(self):
        message = FakeMessage(None, "def sample():\n    return 1")
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            await debug.debug_command(message)
            await debug.debug_message_listener(message)

        self.assertIn("دسترسی", message.answers[0])
        self.assertEqual(len(message.answers), 1)

    async def test_allowed_ids_are_read_from_django_settings(self):
        with patch.object(debug.settings, "DEBUG_ALLOWED_IDS", [101]):
            self.assertTrue(debug._is_debug_allowed(101))
            self.assertFalse(debug._is_debug_allowed(102))


if __name__ == "__main__":
    unittest.main()
