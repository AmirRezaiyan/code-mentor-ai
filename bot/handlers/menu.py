from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router()

@router.message(Command("menu"))
async def menu_handler(message: Message):
    await message.answer(
        "📌 **منوی ربات Dev Mentor**\n\n"
        "▶️ `/start` — شروع و ثبت‌نام در ربات\n"
        "🔥 `/daily_challenge` — دریافت چالش برنامه‌نویسی امروز\n"
        "✅ `/challenge_done` — ثبت انجام چالش امروز\n"
        "📚 `/my_attempts` — مشاهده تلاش‌ها و استریک‌ها\n"
        "🧠 `/advice` — دریافت راهنمایی و منتورینگ\n"
        "👤 `/profile` — مشاهده یا ویرایش پروفایل\n\n"
        "🔗 `/explain_github` — ارسال لینک GitHub برای توضیح پروژه\n\n"
        "💡 نکته: هر روز با انجام چالش، استریک خودت رو حفظ کن 🚀"
    )
