import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async

from bot.services.achievements_service import (
    get_leaderboard_sync,
    set_leaderboard_opt_in_sync,
    synchronize_achievements_sync,
)
from bot.ui.keyboards import (
    ACHIEVEMENTS_BUTTON,
    LEADERBOARD_BUTTON,
    leaderboard_keyboard,
    main_menu_keyboard,
)
from bot.ui.messages import format_achievements_report, format_leaderboard

router = Router()
logger = logging.getLogger(__name__)


async def _telegram_id(source) -> int | None:
    return getattr(getattr(source, "from_user", None), "id", None)


@router.message(Command("achievements"))
@router.message(F.text == ACHIEVEMENTS_BUTTON)
async def achievements_handler(message: Message):
    telegram_id = await _telegram_id(message)
    if telegram_id is None:
        await message.answer("به اطلاعات حساب تلگرامت دسترسی ندارم. دوباره تلاش کن.")
        return

    try:
        report = await sync_to_async(synchronize_achievements_sync)(telegram_id)
        await message.answer(
            format_achievements_report(report),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
    except Exception:
        logger.exception("Could not load achievements for telegram_id=%s", telegram_id)
        await message.answer(
            "فعلاً دستاوردها آماده نشدند. سابقهٔ یادگیری‌ات تغییری نکرده است؛ کمی بعد دوباره تلاش کن.",
            reply_markup=main_menu_keyboard(),
        )


async def _show_leaderboard(
    message: Message,
    telegram_id: int,
    period: str,
    *,
    edit: bool = False,
):
    try:
        report = await sync_to_async(get_leaderboard_sync)(
            telegram_id,
            period=period,
        )
        rendered = format_leaderboard(report)
        markup = leaderboard_keyboard(
            period=period,
            opted_in=bool(report and report.get("is_opted_in")),
        )
    except Exception:
        logger.exception("Could not load leaderboard for telegram_id=%s", telegram_id)
        rendered = (
            "فعلاً جدول امتیازها آماده نشد. کمی بعد دوباره تلاش کن؛ "
            "تنظیم حریم خصوصی حسابت تغییر نکرده است."
        )
        markup = main_menu_keyboard()

    if edit:
        try:
            await message.edit_text(
                rendered,
                parse_mode="HTML",
                reply_markup=markup,
            )
            return
        except Exception:
            logger.debug("Could not edit leaderboard message; sending a new one", exc_info=True)

    await message.answer(
        rendered,
        parse_mode="HTML",
        reply_markup=markup,
    )


@router.message(Command("leaderboard"))
@router.message(F.text == LEADERBOARD_BUTTON)
async def leaderboard_handler(message: Message):
    telegram_id = await _telegram_id(message)
    if telegram_id is None:
        await message.answer("به اطلاعات حساب تلگرامت دسترسی ندارم. دوباره تلاش کن.")
        return
    await _show_leaderboard(message, telegram_id, "all")


@router.callback_query(F.data.startswith("leaderboard:"))
async def leaderboard_callback(query: CallbackQuery):
    telegram_id = await _telegram_id(query)
    message = query.message
    if telegram_id is None or message is None:
        await query.answer("اطلاعات حساب در دسترس نیست.", show_alert=True)
        return

    parts = (getattr(query, "data", "") or "").split(":")
    if len(parts) != 3:
        await query.answer("این گزینه معتبر نیست.", show_alert=True)
        return

    action, value = parts[1], parts[2]
    if action == "period":
        if value not in {"all", "30d"}:
            await query.answer("بازهٔ انتخاب‌شده معتبر نیست.", show_alert=True)
            return
        await query.answer()
        await _show_leaderboard(message, telegram_id, value, edit=True)
        return

    if action not in {"join", "leave"} or value not in {"all", "30d"}:
        await query.answer("این گزینه معتبر نیست.", show_alert=True)
        return

    try:
        updated = await sync_to_async(set_leaderboard_opt_in_sync)(
            telegram_id,
            action == "join",
        )
    except Exception:
        logger.exception("Could not update leaderboard privacy for telegram_id=%s", telegram_id)
        await query.answer("تنظیم عضویت تغییر نکرد. دوباره تلاش کن.", show_alert=True)
        return

    if updated is None:
        await query.answer("حساب کاربری پیدا نشد. ابتدا /start را بزن.", show_alert=True)
        return

    if updated:
        await query.answer("عضویت فعال شد؛ نام کاربری‌ات فقط در جدول کاربران عضو نمایش داده می‌شود.")
    else:
        await query.answer("از جدول خارج شدی؛ از این لحظه نامت نمایش داده نمی‌شود.")
    await _show_leaderboard(message, telegram_id, value, edit=True)
