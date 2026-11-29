import html
from collections.abc import Iterable, Mapping
from typing import Any

MAX_MESSAGE_LENGTH = 4096


def escape_html(value: Any, limit: int = 1000) -> str:
    text = "" if value is None else str(value)
    parts = []
    output_length = 0
    truncated = False
    for character in text:
        escaped = html.escape(character, quote=False)
        if output_length + len(escaped) > limit:
            truncated = True
            break
        parts.append(escaped)
        output_length += len(escaped)
    if truncated and output_length < limit:
        parts.append("…")
    return "".join(parts)


def format_challenge(challenge: Mapping[str, Any], user: Any) -> str:
    level = {
        "junior": "تازه‌کار",
        "mid": "متوسط",
        "senior": "پیشرفته",
    }.get(getattr(user, "experience_level", None), "ثبت‌نشده")
    language = getattr(user, "primary_language", None) or "ثبت‌نشده"
    hint = challenge.get("hint")
    hint_status = "راهنما آماده است؛ از دکمهٔ پایین استفاده کن." if hint else "برای این چالش راهنمایی ثبت نشده است."
    return (
        "<b>🎯 چالش روز</b>\n\n"
        f"<b>{escape_html(challenge.get('title') or 'چالش برنامه‌نویسی', 300)}</b>\n\n"
        f"{escape_html(challenge.get('description') or 'توضیحی برای این چالش ثبت نشده است.', 2500)}\n\n"
        f"سطح: {escape_html(level, 60)}  |  زبان: {escape_html(language, 100)}\n\n"
        f"{hint_status}\n"
        "برای بررسی راه‌حل، از دکمهٔ «ارسال راه‌حل» استفاده کن یا /challenge_done را بزن."
    )


def format_profile(user: Any) -> str:
    return (
        "<b>👤 پروفایل من</b>\n\n"
        f"زبان برنامه‌نویسی: {escape_html(getattr(user, 'primary_language', None) or 'ثبت‌نشده', 200)}\n"
        f"سطح تجربه: {escape_html(getattr(user, 'experience_level', None) or 'ثبت‌نشده', 100)}\n"
        f"هدف یادگیری: {escape_html(getattr(user, 'goal', None) or 'ثبت‌نشده', 600)}\n"
        f"نام کاربری: {escape_html(getattr(user, 'username', None) or 'ثبت‌نشده', 200)}"
    )


def format_attempts(attempts: Iterable[Mapping[str, Any]], streak: int) -> str:
    rows = []
    for attempt in attempts:
        date = attempt.get("date")
        date_text = date.isoformat() if hasattr(date, "isoformat") else str(date or "—")
        challenge = attempt.get("challenge_key") or "چالش روزانه"
        rows.append(f"• {escape_html(date_text, 40)} — {escape_html(challenge, 240)}")
    if not rows:
        return "<b>📈 پیشرفت من</b>\n\nهنوز تلاشی ثبت نشده است. از منو یک چالش روزانه بگیر تا شروع کنیم."
    return (
        "<b>📈 پیشرفت من</b>\n\n"
        f"تلاش‌های اخیر:\n{chr(10).join(rows[:10])}\n\n"
        f"🔥 تداوم فعلی: {max(0, streak)} روز"
    )


def format_submission_feedback(
    feedback: Any,
    streak: int,
    used_local: bool,
    verification_score: float | None = None,
    verification_reason: str | None = None,
) -> str:
    try:
        score = max(0.0, min(1.0, float(feedback.score or 0.0))) * 10
    except (AttributeError, TypeError, ValueError):
        score = 0.0
    sections = [
        "<b>✅ راه‌حل ثبت شد</b>",
        f"🎯 نمره شما: {score:.1f}/10",
        f"🔥 استریک شما اکنون: {max(1, streak)} روز",
    ]
    if verification_score is not None:
        sections.append(f"امتیاز تطبیق راه‌حل: {verification_score:.2f}/1")
    if verification_reason:
        sections.append(f"توضیح ارزیابی:\n{escape_html(verification_reason, 500)}")
    for title, attribute in (
        ("نقاط قوت", "strengths"),
        ("موارد قابل بهبود", "weaknesses"),
        ("پیشنهاد بعدی", "suggestions"),
    ):
        value = getattr(feedback, attribute, None) or "—"
        sections.append(f"<b>{title}</b>\n{escape_html(value, 700)}")
    if used_local:
        sections.append("<i>بازخورد محلی ارائه شد؛ سرویس هوش مصنوعی در دسترس نبود.</i>")
    return "\n\n".join(sections)


def format_result(title: str, body: str, limit: int = 3600) -> str:
    return f"<b>{escape_html(title, 200)}</b>\n\n{escape_html(body, limit)}"
