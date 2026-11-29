import unittest
from types import SimpleNamespace

from bot.ui.keyboards import (
    challenge_keyboard,
    main_menu_keyboard,
    onboarding_keyboard,
    retry_keyboard,
)
from bot.ui.messages import (
    MAX_MESSAGE_LENGTH,
    escape_html,
    format_challenge,
    format_profile,
)


class UIComponentTests(unittest.TestCase):
    def test_main_menu_has_consistent_primary_navigation(self):
        markup = main_menu_keyboard()
        labels = [button.text for row in markup.keyboard for button in row]

        self.assertEqual(len(labels), 8)
        self.assertIn("🔥 چالش روز", labels)
        self.assertIn("📨 ارسال راه‌حل", labels)
        self.assertIn("❔ راهنما", labels)

    def test_onboarding_keyboard_offers_back_and_cancel_for_later_steps(self):
        markup = onboarding_keyboard("goal")
        labels = [button.text for row in markup.keyboard for button in row]

        self.assertIn("بازگشت", labels)
        self.assertIn("لغو عملیات", labels)

    def test_contextual_keyboard_callbacks_have_matching_namespaces(self):
        callbacks = {
            button.callback_data
            for row in challenge_keyboard().inline_keyboard
            for button in row
        }
        retry_callbacks = {
            button.callback_data
            for row in retry_keyboard("challenge:retry").inline_keyboard
            for button in row
        }

        self.assertIn("challenge:hint", callbacks)
        self.assertIn("nav:submit", callbacks)
        self.assertIn("challenge:retry", retry_callbacks)

    def test_dynamic_message_values_are_escaped_and_bounded(self):
        challenge = format_challenge(
            {"title": "<script>", "description": "<&" * MAX_MESSAGE_LENGTH, "hint": "look"},
            SimpleNamespace(experience_level="junior", primary_language="Python"),
        )
        profile = format_profile(
            SimpleNamespace(primary_language="<Python>", experience_level="mid", goal="x" * 5000, username=None)
        )

        self.assertIn("&lt;script&gt;", challenge)
        self.assertNotIn("<script>", challenge)
        self.assertLess(len(challenge), MAX_MESSAGE_LENGTH)
        self.assertIn("&lt;Python&gt;", profile)
        self.assertLess(len(profile), MAX_MESSAGE_LENGTH)

    def test_escape_html_does_not_cut_an_entity(self):
        self.assertEqual(escape_html("&&", limit=5), "&amp;")


if __name__ == "__main__":
    unittest.main()
