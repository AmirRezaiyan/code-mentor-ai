import asyncio
import unittest
from unittest.mock import patch

from tests import support
from bot.services import gemini_client


class GeminiClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_direct_gemini_call_is_bounded_by_configured_timeout(self):
        async def slow_sync_call(*args, **kwargs):
            await asyncio.sleep(1)
            return "late response"

        with patch.object(gemini_client.settings, "AI_REQUEST_TIMEOUT", 0.01), patch.object(
            gemini_client, "sync_to_async", return_value=slow_sync_call
        ), patch.object(gemini_client, "_genai_mod", object()):
            result = await gemini_client.call_gemini("test prompt")

        self.assertIn("timed out", result)


if __name__ == "__main__":
    unittest.main()
