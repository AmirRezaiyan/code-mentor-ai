from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command
from asgiref.sync import sync_to_async
from bot.services.advice_service import generate_user_advice
from bot.models import BotUser
import logging

router = Router()
logger = logging.getLogger(__name__)

@router.message(Command("advice"))
async def advice_handler(message: Message):
    user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=message.from_user.id).first())()
    if not user:
        await message.answer("❗ اول با /start در ربات ثبت نام کن.")
        return

    if not (user.primary_language and user.experience_level and user.goal):
        await message.answer("❗ پروفایل شما کامل نیست. لطفا /start را اجرا کن و اطلاعات را تکمیل کن.")
        return

    await message.answer("⏳ دارم برات توصیه شخصی‌سازی‌شده آماده می‌کنم...")

    try:
        advice_text = await generate_user_advice(user)
        await message.answer(advice_text)
    except Exception as exc:
        logger.exception("Unhandled error while generating advice: %s", exc)
        await message.answer("⚠️ خطایی رخ داد. بعداً دوباره امتحان کن.")
