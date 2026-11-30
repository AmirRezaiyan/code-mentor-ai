import unittest
from types import SimpleNamespace

from bot.ui.keyboards import (
    challenge_keyboard,
    experience_keyboard,
    goal_clarification_keyboard,
    goal_retry_keyboard,
    main_menu_keyboard,
    onboarding_keyboard,
    retry_keyboard,
)
from bot.ui.messages import (
    MAX_MESSAGE_LENGTH,
    escape_html,
    format_challenge,
    format_language_confirmation,
    format_onboarding_prompt,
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

    def test_onboarding_keyboards_offer_language_goal_and_experience_choices(self):
        languages = {button.text for row in onboarding_keyboard("language").keyboard for button in row}
        goals = {button.text for row in onboarding_keyboard("goal").keyboard for button in row}
        experience = {
            button.callback_data
            for row in experience_keyboard().inline_keyboard
            for button in row
        }
        clarifications = {button.text for row in goal_clarification_keyboard().keyboard for button in row}
        retries = {button.callback_data for row in goal_retry_keyboard().inline_keyboard for button in row}

        self.assertIn("Python", languages)
        self.assertIn("➕ زبان دیگر", languages)
        self.assertIn("استخدام بک‌اند", goals)
        self.assertIn("هدف شخصی", goals)
        self.assertEqual(
            {"onboarding:experience:junior", "onboarding:experience:mid", "onboarding:experience:senior", "onboarding:back", "onboarding:cancel"},
            experience,
        )
        self.assertTrue({"فریلنسری", "استخدام", "ساخت محصول", "تقویت مهارت‌ها"}.issubset(clarifications))
        self.assertIn("onboarding:goal:retry", retries)

    def test_onboarding_and_profile_messages_use_html_and_escape_dynamic_values(self):
        profile = format_profile(
            SimpleNamespace(primary_language="<Python>", experience_level="mid", goal="<build & ship>", username="<@learner>", adaptive_difficulty="hard")
        )
        prompts = [format_onboarding_prompt(step) for step in ("language", "experience", "goal")]

        self.assertIn("<b>👤 پروفایل من</b>", profile)
        self.assertIn("&lt;Python&gt;", profile)
        self.assertIn("&lt;@learner&gt;", profile)
        self.assertIn("سختی فعلی چالش‌ها: دشوار", profile)
        self.assertNotIn("<@learner>", profile)
        self.assertTrue(all("<b>تنظیم پروفایل</b>" in prompt for prompt in prompts))
        self.assertTrue(all("**" not in prompt for prompt in prompts))
        self.assertNotIn("**", profile)

        confirmation = format_language_confirmation("<Ballerina>")
        self.assertIn("&lt;Ballerina&gt;", confirmation)
        self.assertNotIn("<Ballerina>", confirmation)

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
            SimpleNamespace(primary_language="<Python>", experience_level="mid", goal="x" * 5000, username=None, adaptive_difficulty="easy")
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
