from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command
from asgiref.sync import sync_to_async
from bot.models import BotUser

router = Router()

@sync_to_async
def get_user(telegram_id):
    try:
        return BotUser.objects.get(telegram_id=telegram_id)
    except BotUser.DoesNotExist:
        return None

@router.message(Command("profile"))
async def profile_handler(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await message.answer("⚠️ اطلاعاتی پیدا نشد. لطفاً ابتدا با /start وارد شو.")
        return
    created_at = user.created_at.strftime("%Y-%m-%d %H:%M:%S") if user.created_at else "—"
    await message.answer(
        f"👤 پروفایل تو:\n\n"
        f"🆔 تلگرام: {user.telegram_id}\n"
        f"💻 نام کاربری: {user.username or 'ثبت نشده'}\n"
        f"📝 زبان برنامه‌نویسی: {user.primary_language or 'ثبت نشده'}\n"
        f"📈 سطح تجربه: {user.experience_level or 'ثبت نشده'}\n"
        f"🎯 هدف: {user.goal or 'ثبت نشده'}\n"
        f"⏱ ثبت شده: {created_at}"
    )
