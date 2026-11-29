import logging
import re

from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command
from django.conf import settings

from bot.services.github_explain_service import explain_github_repo
from bot.utils.security import UserRateLimiter

logger = logging.getLogger(__name__)
router = Router()


GITHUB_RE = re.compile(r"https?://github\.com/[^\s]+/[^\s]+", re.I)
_explain_limiter = UserRateLimiter(settings.GITHUB_EXPLAIN_COOLDOWN_SECONDS)


def _allow_explain_request(message: Message) -> bool:
    user_id = getattr(message.from_user, "id", None)
    return user_id is not None and _explain_limiter.allow(user_id)


@router.message(Command("explain_github"))
async def explain_github_command(message: Message):
    text = (message.text or "").strip()
    if text.startswith("/"):
        parts = text.split(None, 1)
        text = parts[1] if len(parts) > 1 else ""

    if not text:
        await message.answer("لطفاً لینک مخزن GitHub را بعد از فرمان ارسال کنید، یا خود لینک را بفرستید.")
        return
    m = GITHUB_RE.search(text)
    if not m:
        await message.answer("لطفاً یک لینک GitHub معتبر ارسال کنید (مثال: https://github.com/owner/repo).")
        return
    if not _allow_explain_request(message):
        await message.answer("لطفاً کمی صبر کنید و سپس دوباره درخواست تحلیل مخزن بفرستید.")
        return
    repo_url = m.group(0)
    await message.answer("در حال بررسی مخزن... صبور باشید، ممکن است چند ثانیه طول بکشد.")
    try:
        result = await explain_github_repo(repo_url)
    except Exception as exc:
        logger.exception("Error explaining repo: %s", exc)
        await message.answer("خطا در تحلیل مخزن. لطفاً دوباره تلاش کنید.")
        return
    await message.answer(result)


@router.message(lambda m: bool(m.text) and GITHUB_RE.search(m.text))
async def catch_github_url(message: Message):
    text = message.text or ""
    m = GITHUB_RE.search(text)
    if not m:
        return
    if not _allow_explain_request(message):
        await message.answer("لطفاً کمی صبر کنید و سپس دوباره درخواست تحلیل مخزن بفرستید.")
        return
    repo_url = m.group(0)
    await message.answer("در حال بررسی مخزن... صبور باشید، ممکن است چند ثانیه طول بکشد.")
    try:
        result = await explain_github_repo(repo_url)
    except Exception as exc:
        logger.exception("Error explaining repo: %s", exc)
        await message.answer("خطا در تحلیل مخزن. لطفاً دوباره تلاش کنید.")
        return
    await message.answer(result)
