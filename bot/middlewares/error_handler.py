import logging
import traceback

from aiogram.types import ErrorEvent

from bot.ui.keyboards import main_menu_keyboard

logger = logging.getLogger(__name__)


async def global_error_handler(event: ErrorEvent) -> bool:
    update = event.update
    exception = event.exception
    callback = update.callback_query
    message = update.message or update.edited_message
    update_type = "callback_query" if callback else "message" if message else "other"
    actor = callback.from_user if callback else message.from_user if message else None
    user_id = getattr(actor, "id", None)
    extracted_frames = traceback.extract_tb(exception.__traceback__) if exception.__traceback__ else []
    frames = "".join(traceback.format_list(extracted_frames))
    handler_name = extracted_frames[-1].name if extracted_frames else "unknown"
    logger.error(
        "Unhandled bot exception update_id=%s update_type=%s handler=%s user_id=%s exception_type=%s\n%s",
        update.update_id,
        update_type,
        handler_name,
        user_id,
        type(exception).__name__,
        frames,
    )

    if callback:
        try:
            await callback.answer(
                "این عملیات با خطا روبه‌رو شد. دوباره تلاش کن یا به منوی اصلی برگرد.",
                show_alert=True,
            )
        except Exception as acknowledgement_error:
            logger.warning(
                "Could not acknowledge failed callback update_id=%s error_type=%s",
                update.update_id,
                type(acknowledgement_error).__name__,
            )
            callback_message = callback.message
            if callback_message and hasattr(callback_message, "answer"):
                try:
                    await callback_message.answer(
                        "این عملیات با خطا روبه‌رو شد. دوباره تلاش کن یا /menu را بزن.",
                        reply_markup=main_menu_keyboard(),
                    )
                except Exception as response_error:
                    logger.warning(
                        "Could not send callback error response update_id=%s error_type=%s",
                        update.update_id,
                        type(response_error).__name__,
                    )
        return True

    if message:
        try:
            await message.answer(
                "یک خطای پیش‌بینی‌نشده رخ داد. دوباره تلاش کن یا /menu را بزن.",
                reply_markup=main_menu_keyboard(),
            )
        except Exception as response_error:
            logger.warning(
                "Could not send global error response update_id=%s error_type=%s",
                update.update_id,
                type(response_error).__name__,
            )
    return True
