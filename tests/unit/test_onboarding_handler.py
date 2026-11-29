import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tests import support
from bot.handlers import onboarding
from bot.states import Onboarding


class FakeState:
    def __init__(self, value=Onboarding.language.state):
        self.value = value
        self.cleared = False

    async def get_state(self):
        return self.value

    async def set_state(self, value):
        self.value = value.state

    async def clear(self):
        self.value = None
        self.cleared = True


class FakeMessage:
    def __init__(self, text=None):
        self.text = text
        self.from_user = SimpleNamespace(id=42)
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append((text, kwargs))


class OnboardingHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_language_is_rejected_without_advancing(self):
        state = FakeState()
        message = FakeMessage("   ")
        save = patch.object(onboarding, "update_user_field", AsyncMock())
        save_mock = save.start()
        self.addCleanup(save.stop)

        await onboarding.language_handler(message, state)

        save_mock.assert_not_awaited()
        self.assertEqual(state.value, Onboarding.language.state)
        self.assertIn("1 تا 100", message.answers[-1][0])

    async def test_experience_choices_are_saved_before_advancing(self):
        state = FakeState(Onboarding.experience.state)
        message = FakeMessage("🟡 متوسط")
        save = patch.object(onboarding, "update_user_field", AsyncMock())
        save_mock = save.start()
        self.addCleanup(save.stop)

        await onboarding.experience_handler(message, state)

        save_mock.assert_awaited_once_with(42, "experience_level", "mid")
        self.assertEqual(state.value, Onboarding.goal.state)

    async def test_database_failure_keeps_current_step_and_offers_retry(self):
        state = FakeState()
        message = FakeMessage("Python")
        save = patch.object(onboarding, "update_user_field", AsyncMock(side_effect=RuntimeError("db failure")))
        save.start()
        self.addCleanup(save.stop)

        await onboarding.language_handler(message, state)

        self.assertEqual(state.value, Onboarding.language.state)
        self.assertIn("دوباره", message.answers[-1][0])

    async def test_cancel_clears_state_and_returns_main_menu(self):
        state = FakeState(Onboarding.goal.state)
        message = FakeMessage("لغو عملیات")

        await onboarding.cancel_onboarding(message, state)

        self.assertTrue(state.cleared)
        self.assertIsNotNone(message.answers[-1][1].get("reply_markup"))

    async def test_goal_save_completes_profile_and_clears_state(self):
        user = SimpleNamespace(primary_language="Python", experience_level="mid", goal="build tools", username="learner")
        state = FakeState(Onboarding.goal.state)
        message = FakeMessage("build tools")
        save = patch.object(onboarding, "update_user_field", AsyncMock(return_value=user))
        save_mock = save.start()
        self.addCleanup(save.stop)

        await onboarding.goal_handler(message, state)

        save_mock.assert_awaited_once_with(42, "goal", "build tools")
        self.assertTrue(state.cleared)
        self.assertIn("پروفایلت تکمیل شد", message.answers[-1][0])
        self.assertIsNotNone(message.answers[-1][1].get("reply_markup"))


if __name__ == "__main__":
    unittest.main()