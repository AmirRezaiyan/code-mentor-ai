import logging

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from asgiref.sync import sync_to_async

from bot.states import Onboarding
from bot.models import BotUser
from bot.ui.keyboards import (
    BACK_BUTTON,
    CANCEL_BUTTON,
    MENU_BUTTONS,
    main_menu_keyboard,
    onboarding_keyboard,
)
from bot.ui.messages import format_profile

router = Router()
logger = logging.getLogger(__name__)

@sync_to_async
def update_user_field(telegram_id: int, field: str, value: str) -> BotUser:
    user = BotUser.objects.get(telegram_id=telegram_id)
    setattr(user, field, value)
    user.save()
    return user

ONBOARDING_STATES = (Onboarding.language, Onboarding.experience, Onboarding.goal)


async def _save_step(message: Message, state: FSMContext, field: str, value: str, next_state, next_step: str):
    try:
        await update_user_field(message.from_user.id, field, value)
    except Exception:
        logger.exception("Could not save onboarding field=%s user_id=%s", field, message.from_user.id)
        await message.answer("این مرحله ذخیره نشد. همان پاسخ را دوباره بفرست تا دوباره تلاش کنم.")
        return False
    await state.set_state(next_state)
    await message.answer(_step_prompt(next_step), reply_markup=onboarding_keyboard(next_step))
    return True


def _step_prompt(step: str) -> str:
    if step == "language":
        return "گام ۱ از ۳ | زبان برنامه‌نویسی\nنام زبان مورد علاقه‌ات را بفرست؛ مثلاً Python یا Go."
    if step == "experience":
        return "گام ۲ از ۳ | سطح تجربه\nیکی از گزینه‌ها را انتخاب کن یا junior، mid، senior بنویس."
    return "گام ۳ از ۳ | هدف یادگیری\nهدفت را در یک جمله کوتاه بنویس."


@router.message(StateFilter(*ONBOARDING_STATES), Command("cancel"))
@router.message(StateFilter(*ONBOARDING_STATES), F.text == CANCEL_BUTTON)
async def cancel_onboarding(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "ثبت پروفایل لغو شد. هر زمان آماده بودی /start را بزن.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(StateFilter(*ONBOARDING_STATES), Command("menu", "help"))
async def leave_onboarding_for_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "ثبت‌نام متوقف شد و اطلاعات ذخیره‌شده باقی ماند. برای ادامهٔ بعدی /start را بزن.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(StateFilter(Onboarding.experience), F.text == BACK_BUTTON)
async def back_to_language(message: Message, state: FSMContext):
    await state.set_state(Onboarding.language)
    await message.answer(_step_prompt("language"), reply_markup=onboarding_keyboard("language"))


@router.message(StateFilter(Onboarding.goal), F.text == BACK_BUTTON)
async def back_to_experience(message: Message, state: FSMContext):
    await state.set_state(Onboarding.experience)
    await message.answer(_step_prompt("experience"), reply_markup=onboarding_keyboard("experience"))


@router.message(StateFilter(*ONBOARDING_STATES), F.text.in_(MENU_BUTTONS))
async def keep_onboarding_step(message: Message, state: FSMContext):
    current = await state.get_state()
    step = "language" if current == Onboarding.language.state else "experience" if current == Onboarding.experience.state else "goal"
    await message.answer(
        "برای تکمیل پروفایل، ابتدا همین گام را انجام بده یا «لغو عملیات» را انتخاب کن.",
        reply_markup=onboarding_keyboard(step),
    )

@router.message(StateFilter(Onboarding.language), F.text & ~F.text.startswith("/"))
async def language_handler(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text or len(text) > 100:
        await message.answer("نام زبان باید بین 1 تا 100 نویسه باشد. دوباره بفرست.", reply_markup=onboarding_keyboard("language"))
        return
    await _save_step(message, state, "primary_language", text, Onboarding.experience, "experience")

@router.message(StateFilter(Onboarding.experience), F.text & ~F.text.startswith("/"))
async def experience_handler(message: Message, state: FSMContext):
    text = (message.text or "").strip().lower()
    mapping = {
        "jr": "junior", "jun": "junior", "junior": "junior", "🟢 تازه‌کار": "junior", "تازه‌کار": "junior",
        "mid": "mid", "متوسط": "mid", "🟡 متوسط": "mid",
        "sen": "senior", "senior": "senior", "پیشرفته": "senior", "🔵 پیشرفته": "senior",
    }
    text_norm = mapping.get(text, text)
    if text_norm not in {"junior", "mid", "senior"}:
        await message.answer("سطح را با یکی از گزینه‌های junior، mid یا senior انتخاب کن.", reply_markup=onboarding_keyboard("experience"))
        return
    await _save_step(message, state, "experience_level", text_norm, Onboarding.goal, "goal")

@router.message(StateFilter(Onboarding.goal), F.text & ~F.text.startswith("/"))
async def goal_handler(message: Message, state: FSMContext):
    goal_text = (message.text or "").strip()
    if not goal_text or len(goal_text) > 300:
        await message.answer("هدفت باید بین 1 تا 300 نویسه باشد. دوباره و کوتاه‌تر بفرست.", reply_markup=onboarding_keyboard("goal"))
        return
    try:
        user = await update_user_field(message.from_user.id, "goal", goal_text)
    except Exception:
        logger.exception("Could not save onboarding field=goal user_id=%s", message.from_user.id)
        await message.answer("هدفت ذخیره نشد. همان پاسخ را دوباره بفرست تا دوباره تلاش کنم.")
        return
    await state.clear()
    await message.answer(
        f"✅ پروفایلت تکمیل شد.\n\n{format_profile(user)}\n\nاز منو یک بخش را انتخاب کن.",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(),
    )


@router.message(StateFilter(*ONBOARDING_STATES), ~F.text)
async def reject_non_text_onboarding_input(message: Message, state: FSMContext):
    current = await state.get_state()
    step = "language" if current == Onboarding.language.state else "experience" if current == Onboarding.experience.state else "goal"
    await message.answer("برای این مرحله لطفاً پاسخ متنی بفرست.", reply_markup=onboarding_keyboard(step))
