import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tests import support
from bot.services import challenge_service


class DailyChallengeServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = SimpleNamespace(telegram_id=101, id=1, primary_language="Python", experience_level="junior", goal="testing")

    async def test_valid_json_challenge_is_saved_and_returned(self):
        generated = {"title": "Unique words", "description": "Count unique words.", "hint": "Use a set."}
        saved = {**generated, "challenge_key": "unique-words", "date": challenge_service.timezone.localdate()}
        existing = patch.object(challenge_service, "_get_existing_daily_challenge_sync", AsyncMock(return_value=None))
        provider = patch.object(challenge_service._provider_manager, "generate_with_fallback", AsyncMock(return_value=json.dumps(generated)))
        save = patch.object(challenge_service, "_save_daily_challenge_sync", AsyncMock(return_value=SimpleNamespace(**saved)))
        existing.start()
        provider.start()
        save_mock = save.start()
        for item in (existing, provider, save):
            self.addCleanup(item.stop)

        result = await challenge_service.generate_and_get_daily_challenge(self.user)

        self.assertEqual(result["title"], "Unique words")
        save_mock.assert_awaited_once()

    async def test_empty_provider_response_is_rejected_without_database_write(self):
        existing = patch.object(challenge_service, "_get_existing_daily_challenge_sync", AsyncMock(return_value=None))
        provider = patch.object(challenge_service._provider_manager, "generate_with_fallback", AsyncMock(return_value=""))
        save = patch.object(challenge_service, "_save_daily_challenge_sync", AsyncMock())
        existing.start()
        provider.start()
        save_mock = save.start()
        for item in (existing, provider, save):
            self.addCleanup(item.stop)

        with self.assertRaises(challenge_service.DailyChallengeUnavailable):
            await challenge_service.generate_and_get_daily_challenge(self.user)
        save_mock.assert_not_awaited()

    async def test_invalid_json_is_rejected_instead_of_saved_as_challenge(self):
        existing = patch.object(challenge_service, "_get_existing_daily_challenge_sync", AsyncMock(return_value=None))
        provider = patch.object(challenge_service._provider_manager, "generate_with_fallback", AsyncMock(return_value="not json"))
        save = patch.object(challenge_service, "_save_daily_challenge_sync", AsyncMock())
        existing.start()
        provider.start()
        save_mock = save.start()
        for item in (existing, provider, save):
            self.addCleanup(item.stop)

        with self.assertRaises(challenge_service.DailyChallengeUnavailable):
            await challenge_service.generate_and_get_daily_challenge(self.user)
        save_mock.assert_not_awaited()

    async def test_existing_challenge_is_returned_without_regeneration(self):
        existing_challenge = SimpleNamespace(
            title="Saved challenge",
            description="Keep this challenge unchanged.",
            hint="Use a set.",
            challenge_key="saved-challenge",
            date=challenge_service.timezone.localdate(),
        )
        existing = patch.object(challenge_service, "_get_existing_daily_challenge_sync", AsyncMock(return_value=existing_challenge))
        provider = patch.object(challenge_service._provider_manager, "generate_with_fallback", AsyncMock())
        save = patch.object(challenge_service, "_save_daily_challenge_sync", AsyncMock())
        existing.start()
        provider_mock = provider.start()
        save_mock = save.start()
        for item in (existing, provider, save):
            self.addCleanup(item.stop)

        result = await challenge_service.generate_and_get_daily_challenge(self.user)

        self.assertEqual(result["title"], "Saved challenge")
        provider_mock.assert_not_awaited()
        save_mock.assert_not_awaited()

    async def test_provider_timeout_is_reported_as_retryable_failure(self):
        existing = patch.object(challenge_service, "_get_existing_daily_challenge_sync", AsyncMock(return_value=None))
        provider = patch.object(challenge_service._provider_manager, "generate_with_fallback", AsyncMock(side_effect=TimeoutError()))
        save = patch.object(challenge_service, "_save_daily_challenge_sync", AsyncMock())
        existing.start()
        provider.start()
        save_mock = save.start()
        for item in (existing, provider, save):
            self.addCleanup(item.stop)

        with self.assertRaises(challenge_service.DailyChallengeUnavailable):
            await challenge_service.generate_and_get_daily_challenge(self.user)
        save_mock.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()