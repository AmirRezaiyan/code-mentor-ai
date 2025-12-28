from aiogram import Router
from aiogram.types import Message
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from asgiref.sync import sync_to_async

from bot.states import Onboarding
from bot.models import BotUser

router = Router()

@sync_to_async
def update_user_field(telegram_id, **kwargs):
    user, _ = BotUser.objects.get_or_create(telegram_id=telegram_id)
    for k, v in kwargs.items():
        setattr(user, k, v)
    user.save()
    return user

AFFIRMATIVE = {"اره", "آره", "yes", "ok", "ready", "باشه"}

@router.message(StateFilter(Onboarding.language))
async def language_handler(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if text.lower() in AFFIRMATIVE:
        await message.answer("لطفاً نام زبان (مثال: Python) رو بفرست.")
        return
    await update_user_field(message.from_user.id, primary_language=text)
    await state.set_state(Onboarding.experience)
    await message.answer("حالا سطح تجربه‌ات رو بگو (junior / mid / senior)")

@router.message(StateFilter(Onboarding.experience))
async def experience_handler(message: Message, state: FSMContext):
    text = (message.text or "").strip().lower()
    mapping = {"jr": "junior", "jun": "junior", "sen": "senior"}
    text_norm = mapping.get(text, text)
    if text_norm not in {"junior", "mid", "senior"}:
        await message.answer("لطفاً یکی از: `junior`, `mid`, `senior` رو وارد کن.")
        return
    await update_user_field(message.from_user.id, experience_level=text_norm)
    await state.set_state(Onboarding.goal)
    await message.answer("هدف اصلی‌ات از برنامه‌نویسی چیه؟")

@router.message(StateFilter(Onboarding.goal))
async def goal_handler(message: Message, state: FSMContext):
    goal_text = (message.text or "").strip()
    await update_user_field(message.from_user.id, goal=goal_text)
    await state.clear()
    user = await sync_to_async(BotUser.objects.get)(telegram_id=message.from_user.id)
    await message.answer(
        "✅ تبریک! اطلاعات ثبت شد.\n\n"
        f"📝 زبان: {user.primary_language or 'ثبت نشده'}\n"
        f"📈 تجربه: {user.experience_level or 'ثبت نشده'}\n"
        f"🎯 هدف: {user.goal or 'ثبت نشده'}\n\n"
        "می‌تونی با /profile پروفایل خودت رو ببینی."
    )
