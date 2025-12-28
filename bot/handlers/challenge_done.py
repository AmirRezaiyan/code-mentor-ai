from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from asgiref.sync import sync_to_async
from django.utils import timezone
import logging

from bot.models import BotUser, DailyChallenge, ChallengeAttempt
from bot.states import ChallengeSubmission
from bot.services.challenge_service import compute_streak_for_user, generate_and_get_daily_challenge

router = Router()
logger = logging.getLogger(__name__)


@router.message(Command("challenge_done"))
async def challenge_done_handler(message: Message, state: FSMContext):
    user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=message.from_user.id).first())()
    if not user:
        await message.answer("⚠️ ابتدا با /start ثبت‌نام کن تا بتوانی چالش‌ها را ثبت کنی.")
        return

    today = timezone.localdate()
    dc = await sync_to_async(lambda: DailyChallenge.objects.filter(user=user, date=today).first())()
    if not dc:
        await message.answer("🔍 امروز هیچ چالشی برایت تعریف نشده است. برای دریافت چالش از /daily_challenge استفاده کن.")
        return

    attempt = await sync_to_async(lambda: ChallengeAttempt.objects.filter(user=user, date=today).first())()
    if attempt:
        await message.answer(
            "✅ شما امروز این چالش را قبلاً ثبت کرده‌اید.\n"
            "عالیه — تداوم تلاش مهم‌تر از یک موفقیت تکی است.\n"
            "برای دریافت چالش بعدی لطفاً فردا دوباره /daily_challenge را اجرا کنید.\n"
            "می‌توانید سابقهٔ تلاش‌ها و وضعیت سلسلهٔ پیاپی خود را با /my_attempts ببینید."
        )
        return

    await state.set_state(ChallengeSubmission.awaiting_submission)
    await state.update_data(challenge_key=dc.challenge_key)
    await message.answer(
        "برای ثبت انجام چالش، لطفاً کد خود را ارسال کنید — می‌توانید متن کد را پیست کنی یا یک فایل متنی (مثلاً .py یا .txt) آپلود کنید.\n\n"
        "⏳ بعد از ارسال، من بررسی می‌کنم و بازخورد حرفه‌ای به تو خواهم داد."
    )