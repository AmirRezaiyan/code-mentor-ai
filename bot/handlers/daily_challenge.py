from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from asgiref.sync import sync_to_async

from bot.models import BotUser
from bot.services.challenge_service import generate_and_get_daily_challenge

router = Router()

@router.message(Command("daily_challenge"))
async def daily_challenge_handler(message: Message):
    user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=message.from_user.id).first())()
    if not user:
        await message.answer("⚠️ ابتدا با /start ثبت‌نام کن تا چالش برایت تولید شود.")
        return

    await message.answer("⏳ دارم چالش روز رو برات آماده می‌کنم...")

    challenge = await generate_and_get_daily_challenge(user)
    if not challenge:
        await message.answer("😕 متأسفانه الان نمی‌توانم چالشی تولید کنم. بعداً امتحان کن.")
        return

    text = f"🔥 چالش امروز:\n\n📌 {challenge['title']}\n\n{challenge['description']}\n\n💡 راهنما: {challenge.get('hint','')}\n\nبرای ثبت انجام: /challenge_done"
    await message.answer(text)
