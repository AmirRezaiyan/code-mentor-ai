import tempfile
import os
import logging
import math
from aiogram.filters import Command, StateFilter
from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from asgiref.sync import sync_to_async
from django.utils import timezone
from bot.services.code_review_service import review_code_structured
from bot.states import ChallengeSubmission
from bot.models import BotUser, DailyChallenge, ChallengeAttempt
from bot.utils.security import is_payload_too_large
from bot.services.challenge_service import (
    acquire_submission_claim,
    finalize_submission,
    release_submission_claim,
    verify_submission,
)

router = Router()
logger = logging.getLogger(__name__)
ALLOWED_SUBMISSION_EXTENSIONS = {
    ".c", ".cpp", ".cs", ".css", ".go", ".html", ".java", ".js", ".json",
    ".kt", ".md", ".php", ".py", ".rb", ".rs", ".sh", ".sql", ".swift",
    ".ts", ".txt",
}

async def _read_document_text(message: Message) -> str | None:
    if not message.document:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            # Never use the user-supplied filename as a filesystem path.
            path = os.path.join(tmpdir, "submission.txt")
            await message.document.download(destination_file=path)
            if is_payload_too_large(None, os.path.getsize(path)):
                return None
            with open(path, "rb") as f:
                raw = f.read(200_001)
            if len(raw) > 200_000:
                return None
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    return raw.decode("latin-1")
                except Exception:
                    return None
    except Exception as exc:
        logger.exception("Failed to download/read document: %s", exc)
        return None

@router.message(StateFilter(ChallengeSubmission.awaiting_submission), Command("cancel"))
async def cancel_submission(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("عملیات ارسال چالش لغو شد.")


@router.message(StateFilter(ChallengeSubmission.awaiting_submission), F.text | F.document)
async def handle_submission(message: Message, state: FSMContext):
    data = await state.get_data()
    challenge_key = data.get("challenge_key")

    user_id = getattr(getattr(message, "from_user", None), "id", None)
    if user_id is None:
        await message.answer("⚠️ شناسه کاربر در دسترس نیست. لطفاً دوباره تلاش کن.")
        await state.clear()
        return

    if message.document:
        filename = getattr(message.document, "file_name", None) or ""
        extension = os.path.splitext(filename)[1].lower()
        if extension not in ALLOWED_SUBMISSION_EXTENSIONS:
            await message.answer("❌ نوع فایل پشتیبانی نمی‌شود. لطفاً فایل متنی یا کد با پسوند مجاز ارسال کنید.")
            await state.clear()
            return

    try:
        user = await sync_to_async(lambda: BotUser.objects.filter(telegram_id=user_id).first())()
    except Exception as exc:
        logger.exception("Failed to load submission user: %s", exc)
        await message.answer("❌ خطایی هنگام دریافت اطلاعات کاربر رخ داد.")
        await state.clear()
        return
    if not user:
        await message.answer("⚠️ کاربری پیدا نشد. ابتدا /start بزن.")
        await state.clear()
        return

    submission_text = None
    if message.text:
        submission_text = message.text.strip()
    elif message.document:
        size = getattr(message.document, "file_size", None)
        if is_payload_too_large(size, None):
            await message.answer("❌ فایل خیلی بزرگ است. لطفاً فایل‌های متنی کوچکتر از 200KB ارسال کنید.")
            await state.clear()
            return
        submission_text = await _read_document_text(message)
        if not submission_text:
            await message.answer("فایل قابل خواندن نبود — لطفاً کد را به صورت متن (paste) یا فایل متنی ارسال کن.")
            await state.clear()
            return

    if not submission_text or not submission_text.strip():
        await message.answer("متن کدی پیدا نشد. لطفاً کد را به صورت متن ارسال کن یا یک فایل متنی آپلود کن.")
        await state.clear()
        return

    today = timezone.localdate()
    try:
        dc = await sync_to_async(lambda: DailyChallenge.objects.filter(user=user, date=today).first())()
    except Exception as exc:
        logger.exception("Failed to load today's challenge: %s", exc)
        await message.answer("❌ خطایی هنگام دریافت چالش امروز رخ داد.")
        await state.clear()
        return
    if not dc:
        await message.answer("خطا: چالشی برای امروز پیدا نشد. لطفاً ابتدا /daily_challenge را امتحان کن.")
        await state.clear()
        return

    try:
        already_completed = await sync_to_async(
            lambda: ChallengeAttempt.objects.filter(user=user, date=today).exists()
        )()
    except Exception as exc:
        logger.exception("Failed to check today's submission: %s", exc)
        await message.answer("❌ خطایی هنگام بررسی وضعیت چالش رخ داد.")
        await state.clear()
        return
    if already_completed:
        await message.answer("✅ تلاش امروز قبلاً ثبت شده است. برای مشاهده تاریخچه از /my_attempts استفاده کنید.")
        await state.clear()
        return

    try:
        claim_token = await sync_to_async(acquire_submission_claim)(user, today)
    except Exception as exc:
        logger.exception("Failed to reserve daily submission: %s", exc)
        await message.answer("❌ خطایی هنگام آماده‌سازی ثبت تلاش رخ داد.")
        await state.clear()
        return
    if claim_token is None:
        await message.answer("⏳ ارسال امروز در حال بررسی است. لطفاً کمی صبر کنید.")
        await state.clear()
        return

    async def release_claim():
        try:
            await sync_to_async(release_submission_claim)(user.id, today, claim_token)
        except Exception as exc:
            logger.exception("Failed to release daily submission reservation: %s", exc)

    try:
        await message.answer("⏳ دارم کدت رو بررسی می‌کنم...")
    except Exception as exc:
        logger.exception("Failed to send submission progress message: %s", exc)
        await release_claim()
        await state.clear()
        return

    try:
        verdict = await verify_submission(user, dc, submission_text)
    except Exception as exc:
        logger.exception("verify_submission error: %s", exc)
        await release_claim()
        await message.answer("⚠️ خطایی هنگام بررسی کد رخ داد — بعداً تلاش کن.")
        await state.clear()
        return

    if not isinstance(verdict, dict) or not isinstance(verdict.get("ok"), bool):
        await release_claim()
        await message.answer("⚠️ پاسخ بررسی کد معتبر نبود — لطفاً دوباره تلاش کن.")
        await state.clear()
        return

    ok = verdict["ok"]
    try:
        score = float(verdict.get("score", 0.0))
    except (TypeError, ValueError):
        score = math.nan
    reason = verdict.get("reason", "")
    if not math.isfinite(score) or not 0 <= score <= 1:
        await release_claim()
        await message.answer("⚠️ پاسخ بررسی کد معتبر نبود — لطفاً دوباره تلاش کن.")
        await state.clear()
        return
    if not isinstance(reason, str):
        reason = str(reason)

    if not ok:
        await release_claim()
        await message.answer(
            f"❌ کد ارسالی به نظر مرتبط یا کامل نیست.\n"
            f"امتیاز مرتبط بودن: {score:.2f}\nدلیل: {reason}\n\n"
            "اگر فکر می‌کنی درست فرستادی، دوباره ارسال کن یا با /daily_challenge چالش را ببین."
        )
        return

    try:
        result = await sync_to_async(finalize_submission)(user.id, today, claim_token, dc.challenge_key)
    except Exception as exc:
        logger.exception("Failed to record challenge attempt: %s", exc)
        await release_claim()
        await message.answer("❌ خطایی هنگام ثبت تلاش رخ داد.")
        await state.clear()
        return
    if not isinstance(result, dict):
        await release_claim()
        await message.answer("❌ پاسخ ثبت تلاش معتبر نبود.")
        await state.clear()
        return
    if result.get("error"):
        await release_claim()
        if result["error"] == "claim_lost":
            await message.answer("⏳ زمان بررسی این ارسال به پایان رسیده است؛ لطفاً دوباره ارسال کنید.")
        elif result["error"] == "already_completed":
            await message.answer("✅ تلاش امروز قبلاً ثبت شده است. برای مشاهده تاریخچه از /my_attempts استفاده کنید.")
        else:
            await message.answer("❌ خطایی هنگام ثبت تلاش رخ داد.")
        await state.clear()
        return

    created = result.get("created")
    if created is False:
        await release_claim()
        await message.answer("✅ تلاش امروز قبلاً ثبت شده است. برای مشاهده تاریخچه از /my_attempts استفاده کنید.")
        await state.clear()
        return
    if created is not True:
        await release_claim()
        await message.answer("❌ پاسخ ثبت تلاش معتبر نبود.")
        await state.clear()
        return

    streak = result.get("streak")
    if isinstance(streak, bool) or not isinstance(streak, int) or streak < 1:
        logger.error("Finalizer returned invalid streak value: %r", streak)
        await message.answer("❌ تلاش ثبت شد، اما وضعیت زنجیره قابل محاسبه نبود.")
        await state.clear()
        return

    if streak <= 1:
        congrats_header = (
            "🎉 تبریک! چالش امروز با موفقیت ثبت شد ✅\n"
            f"سلسله روزهای پیاپی شما اکنون: {streak}\n\n"
        )
    else:
        congrats_header = (
            "🎉 تبریک! چالش امروز با موفقیت ثبت شد ✅\n"
            f"سلسله روزهای پیاپی شما اکنون: {streak} 🔥\n\n"
        )

    await state.clear()

    try:
        feedback_obj, used_local = await review_code_structured(user.id, dc.challenge_key, submission_text, user_level=user.experience_level or "junior")
        numeric_score = float(feedback_obj.score or 0.0)
        feedback_score = f"{(numeric_score * 10):.1f}/10"
        strengths = feedback_obj.strengths or "—"
        weaknesses = feedback_obj.weaknesses or "—"
        suggestions = feedback_obj.suggestions or "—"

        fallback_note = ""
        if used_local:
            fallback_note = "\n\n⚠️ توجه: تولید بازخورد خودکار (AI) در دسترس نبود؛ بازخورد به‌صورت محلی تولید شد."

        combined_reply = (
            congrats_header +
            f"🎯 نمره شما: {feedback_score}\n\n"
            f"💪 نقاط قوت:\n{strengths}\n\n"
            f"⚠️ نقاط ضعف:\n{weaknesses}\n\n"
            f"💡 پیشنهاد برای بهبود:\n{suggestions}"
            + fallback_note
        )
        await message.answer(combined_reply)
    except Exception as exc:
        logger.exception("review_code_structured failed: %s", exc)
        await message.answer(congrats_header + "⚠️ متأسفانه تولید بازخورد AI فعلاً ممکن نیست — بعداً تلاش کنید.")
