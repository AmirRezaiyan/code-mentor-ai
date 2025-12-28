import logging
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from asgiref.sync import sync_to_async

from bot.models import BotUser
from bot.services.challenge_service import get_last_attempts, compute_streak_for_user

logger = logging.getLogger(__name__)
router = Router()


@router.message(Command("my_attempts"))
async def my_attempts_handler(message: Message):
    """
    Show recent challenge attempts for the user and current streak.
    """
    user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=message.from_user.id).first())()
    if not user:
        await message.answer("⚠️ ابتدا با /start ثبت‌نام کن تا تلاش‌هایت ذخیره شود.")
        return

    attempts = await get_last_attempts(user.telegram_id, limit=10)
    if not attempts:
        await message.answer("📭 هنوز تلاشی ثبت نکردی. با /daily_challenge یک چالش بگیر و بعد از انجام /challenge_done بزن.")
        return

    lines = []
    for a in attempts:
        date = a.get("date")
        date_str = date.isoformat() if hasattr(date, "isoformat") else str(date)
        key = a.get("challenge_key") or "generic"
        lines.append(f"• {date_str} — {key}")

    streak = await compute_streak_for_user(user.telegram_id) or 0

    text = "📚 آخرین تلاش‌های تو:\n\n" + "\n".join(lines) + f"\n\n🔥 سلسله روزهای پیاپی: {streak}"
    await message.answer(text)
