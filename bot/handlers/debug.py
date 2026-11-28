import logging
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from asgiref.sync import sync_to_async
from django.conf import settings

from bot.models import BotUser
from bot.utils.security import is_debug_user_allowed
from bot.services.debug_service import debug_code_prompt

router = Router()
logger = logging.getLogger(__name__)
logger.info("bot.handlers.debug module imported")


def _is_debug_allowed(user_id: int | None) -> bool:
    return is_debug_user_allowed(user_id, settings.DEBUG_ALLOWED_IDS)


@router.message(Command("debug"))
async def debug_command(message: Message):
    user_id = getattr(message.from_user, "id", None)
    if not _is_debug_allowed(user_id):
        await message.answer("⛔ دسترسی به این قابلیت برای حساب شما فعال نیست.")
        return

    logger.info("debug_command called by %s", getattr(message.from_user, "id", None))
    def _get_or_create():
        obj, created = BotUser.objects.get_or_create(telegram_id=message.from_user.id, defaults={"username": getattr(message.from_user, "username", None)})
        return obj

    user = await sync_to_async(_get_or_create)()

    text = (message.text or "").strip()
    parts = text.split()
    if len(parts) >= 2:
        arg = parts[1].lower()
        if arg in ("on", "enable", "1"):
            await sync_to_async(lambda: BotUser.objects.filter(telegram_id=user.telegram_id).update(debug_mode=True))()
            await message.answer("🟢 حالت دیباگ فعال شد — حالا هرکدوم از پیام‌های کد شما بررسی خواهد شد.")
            return
        if arg in ("off", "disable", "0"):
            await sync_to_async(lambda: BotUser.objects.filter(telegram_id=user.telegram_id).update(debug_mode=False))()
            await message.answer("🔴 حالت دیباگ غیرفعال شد.")
            return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="On ✅" if user.debug_mode else "On", callback_data="debug:on"),
            InlineKeyboardButton(text="Off ✅" if not user.debug_mode else "Off", callback_data="debug:off"),
        ]
    ])

    status = "فعال" if user.debug_mode else "غیرفعال"
    await message.answer(f"🛠️ حالت دیباگ: {status}\nبرای تغییر، از دکمه‌ها استفاده کنید.", reply_markup=kb)


@router.callback_query(F.data.startswith("debug:"))
async def debug_callback(query: CallbackQuery):
    if not _is_debug_allowed(getattr(query.from_user, "id", None)):
        await query.answer("⛔ دسترسی مجاز نیست.", show_alert=True)
        return

    logger.info("debug_callback by %s data=%s", getattr(query.from_user, "id", None), query.data)
    data = query.data or ""
    action = data.split(":", 1)[1] if ":" in data else ""
    user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=query.from_user.id).first())()
    if not user:
        await query.answer("⚠️ کاربری پیدا نشد.")
        return

    if action == "on":
        await sync_to_async(lambda: BotUser.objects.filter(telegram_id=user.telegram_id).update(debug_mode=True))()
        await query.message.edit_text("🟢 حالت دیباگ فعال شد — حالا هرکدوم از پیام‌های کد شما بررسی خواهد شد.")
        await query.answer()
        return
    if action == "off":
        await sync_to_async(lambda: BotUser.objects.filter(telegram_id=user.telegram_id).update(debug_mode=False))()
        await query.message.edit_text("🔴 حالت دیباگ غیرفعال شد.")
        await query.answer()
        return

    await query.answer()


def _looks_like_code(text: str) -> bool:
    if not text:
        return False
    t = text.strip()
    if "```" in t:
        return True
    lines = t.splitlines()
    if len(lines) >= 2:
        code_indicators = ["def ", "class ", "import ", "console.log", "println", "#include", "public ", "func "]
        for kw in code_indicators:
            if kw in t:
                return True
        if lines[0].strip().endswith(":"):
            return True
        if any(";" in l for l in lines[:5]) or any(":" in l for l in lines[:5]) or any("(" in l for l in lines[:3]):
            return True
    return False


@router.message(lambda m: bool(m.text) and not m.text.strip().startswith("/"))
async def debug_message_listener(message: Message):
    if not _is_debug_allowed(getattr(message.from_user, "id", None)):
        return

    logger.info("debug_message_listener called by %s", getattr(message.from_user, "id", None))
    user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=message.from_user.id).first())()
    if not user:
        logger.info("no BotUser found for %s", getattr(message.from_user, "id", None))
        return
    if not getattr(user, "debug_mode", False):
        logger.info("user %s debug_mode is False", user.telegram_id)
        return

    text = message.text or ""
    if not _looks_like_code(text):
        return

    try:
        await message.answer("⏳ در حال تحلیل کد و جستجوی خطاها... لطفاً صبر کنید.")
    except Exception as exc:
        logger.exception("failed sending 'analysis started' message: %s", exc)

    try:
        resp = await debug_code_prompt(text, language_hint=user.primary_language or None)
        if not resp:
            logger.warning("debug_code_prompt returned empty response for user %s", user.telegram_id)
            resp = "⚠️ پاسخ خالی از سرویس AI دریافت شد. لطفاً دوباره تلاش کنید."
        logger.info("debug handler: sending AI response (head): %s", (resp or "")[:200])
        try:
            await message.answer(resp)
        except Exception as send_exc:
            logger.exception("failed sending AI response: %s", send_exc)
    except Exception as exc:
        logger.exception("debug handler failed while calling AI: %s", exc)
        try:
            await message.answer("⚠️ خطا هنگام تحلیل کد رخ داد — لطفاً بعداً تلاش کنید.")
        except Exception:
            logger.exception("also failed sending error notification to user %s", getattr(message.from_user, "id", None))


@router.message(lambda m: bool(m.text) and m.text.strip().startswith("/"))
async def _debug_log_incoming_command(message: Message):
    try:
        logger.info("incoming command text=%r from=%s", message.text, getattr(message.from_user, "id", None))
    except Exception:
        logger.exception("failed logging incoming command")
