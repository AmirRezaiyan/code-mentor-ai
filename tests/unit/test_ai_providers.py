import json
import unittest

from tests import support
from bot.ai.providers import MockProvider


class MockProviderDifficultyTests(unittest.IsolatedAsyncioTestCase):
    async def test_generates_distinct_content_and_matching_metadata_for_each_level(self):
        provider = MockProvider()
        results = {}

        for difficulty in ("easy", "medium", "hard"):
            prompt = (
                "Produce a DAILY CHALLENGE in strict JSON format ONLY.\n"
                f"Difficulty: {difficulty}\n"
                "Language: Python\nExperience: mid\nGoal: testing\n"
            )
            results[difficulty] = json.loads(await provider.generate(prompt))

        self.assertEqual({value["difficulty"] for value in results.values()}, {"easy", "medium", "hard"})
        self.assertEqual(len({value["title"] for value in results.values()}), 3)
        self.assertIn("بزرگ‌ترین عدد", results["easy"]["title"])
        self.assertIn("فراوانی", results["medium"]["title"])
        self.assertIn("گراف", results["hard"]["title"])
        self.assertIn("Python", results["easy"]["description"])
        self.assertIn("BFS", results["hard"]["description"])

    async def test_rejects_missing_or_unsupported_difficulty(self):
        provider = MockProvider()
        prompt = "DAILY CHALLENGE strict JSON\nDifficulty: expert\nLanguage: Python"

        with self.assertRaisesRegex(ValueError, "explicit"):
            await provider.generate(prompt)


if __name__ == "__main__":
    unittest.main()