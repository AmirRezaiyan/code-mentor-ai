import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async

from bot.services.learning_gamification_service import (
    get_achievement_overview_sync,
    get_leaderboard_sync,
    set_leaderboard_visibility_sync,
)
from bot.ui.keyboards import (
    ACHIEVEMENTS_BUTTON,
    LEADERBOARD_BUTTON,
    gamification_leaderboard_keyboard,
    main_menu_keyboard,
)
from bot.ui.messages import format_achievement_overview, format_learning_leaderboard

router = Router()
logger = logging.getLogger(__name__)


async def _show_achievements(message: Message, telegram_id: int):
    try:
        report = await sync_to_async(get_achievement_overview_sync)(telegram_id)
        await message.answer(
            format_achievement_overview(report),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
    except Exception:
        logger.exception("Could not load achievements for telegram_id=%s", telegram_id)
        await message.answer(
            "فعلاً دستاوردها آمادهٔ نمایش نیستند. امتیازها و سابقه‌ات تغییری نکرده‌اند؛ کمی بعد دوباره تلاش کن.",
            reply_markup=main_menu_keyboard(),
        )


async def _show_leaderboard(
    message: Message,
    telegram_id: int,
    period: str = "monthly",
    *,
    edit: bool = False,
):
    try:
        report = await sync_to_async(get_leaderboard_sync)(telegram_id, period)
        text = format_learning_leaderboard(report)
        keyboard = gamification_leaderboard_keyboard(
            period,
            bool(report and report.get("leaderboard_public")),
        )
        if edit and hasattr(message, "edit_text"):
            try:
                await message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
                return
            except Exception:
                logger.debug("Could not edit leaderboard message", exc_info=True)
        await message.answer(text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        logger.exception("Could not load leaderboard for telegram_id=%s", telegram_id)
        await message.answer(
            "فعلاً جدول رتبه‌بندی آماده نیست. کمی بعد دوباره تلاش کن؛ اطلاعات یادگیری‌ات حفظ شده است.",
            reply_markup=main_menu_keyboard(),
        )


@router.message(Command("achievements"))
@router.message(F.text == ACHIEVEMENTS_BUTTON)
async def achievements_handler(message: Message):
    telegram_id = getattr(getattr(message, "from_user", None), "id", None)
    if telegram_id is None:
        await message.answer("به اطلاعات حساب تلگرامت دسترسی ندارم. دوباره تلاش کن.")
        return
    await _show_achievements(message, telegram_id)


@router.message(Command("leaderboard"))
@router.message(F.text == LEADERBOARD_BUTTON)
async def leaderboard_handler(message: Message):
    telegram_id = getattr(getattr(message, "from_user", None), "id", None)
    if telegram_id is None:
        await message.answer("به اطلاعات حساب تلگرامت دسترسی ندارم. دوباره تلاش کن.")
        return
    await _show_leaderboard(message, telegram_id, "monthly")


@router.callback_query(F.data.startswith("gamify:period:"))
async def leaderboard_period_callback(query: CallbackQuery):
    if query.message is None:
        await query.answer("این پیام دیگر در دسترس نیست.", show_alert=True)
        return
    parts = (query.data or "").split(":")
    if len(parts) != 3 or parts[2] not in {"monthly", "all_time"}:
        await query.answer("بازهٔ انتخاب‌شده معتبر نیست.", show_alert=True)
        return
    await query.answer()
    await _show_leaderboard(query.message, query.from_user.id, parts[2], edit=True)


@router.callback_query(F.data.startswith("gamify:visibility:"))
async def leaderboard_visibility_callback(query: CallbackQuery):
    if query.message is None:
        await query.answer("این پیام دیگر در دسترس نیست.", show_alert=True)
        return
    parts = (query.data or "").split(":")
    if len(parts) != 4 or parts[2] not in {"on", "off"} or parts[3] not in {"monthly", "all_time"}:
        await query.answer("درخواست تغییر حریم خصوصی معتبر نیست.", show_alert=True)
        return
    enabled = parts[2] == "on"
    try:
        result = await sync_to_async(set_leaderboard_visibility_sync)(query.from_user.id, enabled)
    except Exception:
        logger.exception("Could not update leaderboard visibility for telegram_id=%s", query.from_user.id)
        await query.answer("تغییر تنظیمات انجام نشد؛ وضعیت قبلی حفظ شده است.", show_alert=True)
        return
    if result is None:
        await query.answer("پروفایل پیدا نشد. ابتدا /start را بزن.", show_alert=True)
        return
    await query.answer("نمایش عمومی فعال شد." if enabled else "نمایش عمومی غیرفعال شد.")
    await _show_leaderboard(query.message, query.from_user.id, parts[3], edit=True)
