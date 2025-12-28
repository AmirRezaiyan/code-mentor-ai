import json
import textwrap
import logging
from datetime import timedelta
from typing import Optional, List, Dict, Any
from django.db import IntegrityError, transaction

from django.utils import timezone
from django.utils.text import slugify
from asgiref.sync import sync_to_async

from bot.ai.providers import ProviderManager
from bot.models import DailyChallenge, ChallengeAttempt, BotUser

logger = logging.getLogger(__name__)
_provider_manager = ProviderManager()  


def _build_challenge_prompt(user: BotUser, date_str: str | None = None, seed: str | None = None) -> str:
    """
    Build a prompt for the AI that includes:
      - user's profile
      - an explicit date string for uniqueness
      - a tiny seed (user id or hash) to increase diversity across users
    """
    language = getattr(user, "primary_language", None) or "unknown"
    experience = getattr(user, "experience_level", None) or "unknown"
    goal = getattr(user, "goal", None) or "general"
    if date_str is None:
        date_str = timezone.localdate().isoformat()
    seed_line = f"Seed: {seed}" if seed else ""
    prompt = textwrap.dedent(f"""
        You are a senior programming mentor. Produce a single short DAILY CHALLENGE for the user, in strict JSON format ONLY (no extra text).
        JSON keys: "title", "description", "hint".
        Keep title short (<=70 chars). Description: 1-3 short paragraphs. Hint: 1 short sentence.
        Use the user's profile to make it relevant.

        Profile:
        Language: {language}
        Experience: {experience}
        Goal: {goal}

        Date (use this to generate a unique challenge for that date): {date_str}
        {seed_line}

        Return JSON only, e.g. {{"title":"...","description":"...","hint":"..."}}
    """).strip()
    return prompt


@sync_to_async
def _get_existing_daily_challenge_sync(user: BotUser, date) -> Optional[DailyChallenge]:
    return DailyChallenge.objects.filter(user=user, date=date).first()


@sync_to_async
def _save_daily_challenge_sync(user: BotUser, date, title: str, description: str, hint: str) -> DailyChallenge:
    """
    Create or return today's DailyChallenge for user in a race-safe way.
    """
    obj = DailyChallenge.objects.filter(user=user, date=date).first()
    if obj:
        changed = False
        if title and obj.title != title:
            obj.title = title
            changed = True
        if description and obj.description != description:
            obj.description = description
            changed = True
        if hint and obj.hint != hint:
            obj.hint = hint
            changed = True
        if not obj.challenge_key and obj.title:
            obj.challenge_key = slugify(obj.title)[:120]
            changed = True
        if changed:
            obj.save()
        return obj

    try:
        with transaction.atomic():
            obj = DailyChallenge.objects.create(
                user=user,
                date=date,
                title=title or "",
                description=description or "",
                hint=hint or "",
                challenge_key=slugify(title)[:120] if title else None
            )
            return obj
    except IntegrityError:
        obj = DailyChallenge.objects.get(user=user, date=date)
        changed = False
        if title and not obj.title:
            obj.title = title
            changed = True
        if description and not obj.description:
            obj.description = description
            changed = True
        if hint and not obj.hint:
            obj.hint = hint
            changed = True
        if not obj.challenge_key and title:
            obj.challenge_key = slugify(title)[:120]
            changed = True
        if changed:
            obj.save()
        return obj


async def generate_and_get_daily_challenge(user: BotUser) -> Optional[Dict[str, Any]]:
    """
    Ensure a DailyChallenge exists for today for this user:
    - if exists, return it
    - else call AI to generate JSON, parse and save, then return it
    """
    today = timezone.localdate()
    existing = await _get_existing_daily_challenge_sync(user, today)
    if existing:
        logger.debug("Found existing DailyChallenge for user=%s date=%s", user.telegram_id, today)
        return {
            "title": existing.title,
            "description": existing.description,
            "hint": existing.hint,
            "challenge_key": existing.challenge_key,
            "date": existing.date
        }

    prompt = _build_challenge_prompt(user, date_str=today.isoformat(), seed=f"user-{getattr(user,'id',user.telegram_id)}")
    logger.info("Generating daily challenge for user=%s date=%s", getattr(user, "telegram_id", "<unknown>"), today)
    raw = await _provider_manager.generate_with_fallback(prompt)
    logger.debug("AI raw response for challenge (truncated): %s", (raw or "")[:1000])

    parsed = None
    if raw:
        try:
            parsed = json.loads(raw)
        except Exception:
            try:
                start = raw.find("{")
                end = raw.rfind("}") + 1
                if start != -1 and end != -1 and end > start:
                    parsed = json.loads(raw[start:end])
            except Exception as e:
                logger.exception("Failed to parse AI response for challenge: %s", e)
                parsed = None

    if not parsed or not isinstance(parsed, dict):
        title = (raw.splitlines()[0] or "Daily challenge")[:70] if raw else "Daily challenge"
        description = raw.strip() if raw else ""
        hint = ""
        logger.warning("AI returned non-JSON for challenge; using fallback title=%s", title)
    else:
        title = parsed.get("title") or (raw.splitlines()[0] if raw else "Daily challenge")
        description = parsed.get("description") or ""
        hint = parsed.get("hint") or ""

    obj = await _save_daily_challenge_sync(user, today, title, description, hint)
    logger.info("Saved DailyChallenge id=%s user=%s date=%s", getattr(obj, "id", "<nil>"), getattr(user, "telegram_id", "<unknown>"), getattr(obj, "date", "<nil>"))
    return {
        "title": obj.title,
        "description": obj.description,
        "hint": obj.hint,
        "challenge_key": obj.challenge_key,
        "date": obj.date
    }


async def get_daily_challenge(user: BotUser) -> Optional[Dict[str, Any]]:
    return await generate_and_get_daily_challenge(user)


def _compute_streak_sync(user: BotUser, upto_date) -> int:
    streak = 0
    day = upto_date
    while True:
        exists = ChallengeAttempt.objects.filter(user=user, date=day).exists()
        if exists:
            streak += 1
            day = day - timedelta(days=1)
        else:
            break
    return streak


def record_challenge_done_and_compute_streak(telegram_id: int, challenge_key: Optional[str] = None) -> Dict[str, Any]:
    try:
        user = BotUser.objects.get(telegram_id=telegram_id)
    except BotUser.DoesNotExist:
        return {"error": "no_user"}

    today = timezone.localdate()
    dc = DailyChallenge.objects.filter(user=user, date=today).first()
    if challenge_key is None:
        if dc:
            challenge_key = dc.challenge_key
        else:
            return {"error": "no_challenge_today"}

    attempt, created = ChallengeAttempt.objects.get_or_create(
        user=user,
        date=today,
        defaults={"challenge_key": challenge_key}
    )

    if not created:
        streak = _compute_streak_sync(user, upto_date=today)
        return {"created": False, "streak": streak}

    streak = _compute_streak_sync(user, upto_date=today)
    return {"created": True, "streak": streak}


def _get_last_attempts_sync(telegram_id: int, limit: int = 10) -> Optional[List[Dict[str, Any]]]:
    try:
        user = BotUser.objects.get(telegram_id=telegram_id)
    except BotUser.DoesNotExist:
        return None
    qs = ChallengeAttempt.objects.filter(user=user).order_by("-date")[:limit]
    return list(qs.values("date", "challenge_key"))


async def get_last_attempts(telegram_id: int, limit: int = 10) -> Optional[List[Dict[str, Any]]]:
    return await sync_to_async(_get_last_attempts_sync, thread_sensitive=False)(telegram_id, limit)


def _compute_streak_for_user_sync(telegram_id: int) -> Optional[int]:
    try:
        user = BotUser.objects.get(telegram_id=telegram_id)
    except BotUser.DoesNotExist:
        return None
    today = timezone.localdate()
    return _compute_streak_sync(user, upto_date=today)


async def compute_streak_for_user(telegram_id: int) -> Optional[int]:
    return await sync_to_async(_compute_streak_for_user_sync, thread_sensitive=False)(telegram_id)


async def verify_submission(user: BotUser, daily_challenge: DailyChallenge, submission_text: str) -> dict:
    submission_excerpt = submission_text[:4000].replace("```", "'`'`")
    prompt = textwrap.dedent(f"""
        You are an expert code reviewer. The user was assigned this DAILY CHALLENGE:

        Title: {daily_challenge.title}
        Description: {daily_challenge.description}

        Evaluate the submitted code below and return STRICT JSON ONLY with keys:
          - ok (true/false) whether submission likely solves or meaningfully addresses the challenge
          - score (0.0..1.0) confidence
          - reason (short explanation)

        Submission:
        ```
        {submission_excerpt}
        ```

        Return just the JSON object (no extra text).
    """).strip()

    logger.debug("verify_submission prompt length=%d for user=%s", len(prompt), getattr(user, "telegram_id", "<unknown>"))
    raw = await _provider_manager.generate_with_fallback(prompt)
    logger.debug("verify_submission raw response (truncated): %s", (raw or "")[:1000])

    parsed = None
    if raw:
        try:
            parsed = json.loads(raw)
        except Exception:
            try:
                s = raw.find("{")
                e = raw.rfind("}") + 1
                if s != -1 and e != -1 and e > s:
                    parsed = json.loads(raw[s:e])
            except Exception as e:
                logger.exception("Failed to parse verifier JSON: %s", e)
                parsed = None

    if parsed and isinstance(parsed, dict):
        ok = bool(parsed.get("ok", False))
        try:
            score = float(parsed.get("score", 0.0))
        except Exception:
            score = 0.0
        reason = str(parsed.get("reason", ""))[:1000]
        return {"ok": ok, "score": max(0.0, min(1.0, score)), "reason": reason}

    title = (daily_challenge.title or "").lower()
    words = [w for w in title.replace("_", " ").split() if len(w) > 3][:6]
    if not words:
        ok = len(submission_text) > 40
        score = 0.6 if ok else 0.0
        reason = "Fallback: no title keywords; judged by length."
        return {"ok": ok, "score": score, "reason": reason}

    found = sum(1 for w in words if w in submission_text.lower())
    score = found / max(1, len(words))
    ok = score >= 0.5 or (len(submission_text) > 200 and score > 0.25)
    reason = f"Fallback: matched {found}/{len(words)} title keywords."
    return {"ok": ok, "score": float(score), "reason": reason}


async def generate_challenge_from_profile(language: str, experience: str, goal: str) -> Optional[Dict[str, Any]]:
    class _TmpUser:
        def __init__(self, language, experience, goal):
            self.primary_language = language
            self.experience_level = experience
            self.goal = goal

    tmp = _TmpUser(language or "unknown", experience or "unknown", goal or "general")
    prompt = _build_challenge_prompt(tmp, date_str=timezone.localdate().isoformat(), seed="profile-seed")
    raw = await _provider_manager.generate_with_fallback(prompt)

    parsed = None
    if raw:
        try:
            parsed = json.loads(raw)
        except Exception:
            try:
                start = raw.find("{")
                end = raw.rfind("}") + 1
                if start != -1 and end != -1 and end > start:
                    parsed = json.loads(raw[start:end])
            except Exception as e:
                logger.exception("Failed to parse AI response for profile challenge: %s", e)
                parsed = None

    if not parsed or not isinstance(parsed, dict):
        title = (raw.splitlines()[0] or "Daily challenge")[:70] if raw else "Daily challenge"
        description = raw.strip() if raw else ""
        hint = ""
    else:
        title = parsed.get("title") or (raw.splitlines()[0] if raw else "Daily challenge")
        description = parsed.get("description") or ""
        hint = parsed.get("hint") or ""

    return {"title": title, "description": description, "hint": hint, "challenge_key": slugify(title)[:120] if title else None}


async def get_daily_challenge_compat(*args, **kwargs) -> Optional[Dict[str, Any]]:
    if args:
        first = args[0]
        if isinstance(first, BotUser):
            return await generate_and_get_daily_challenge(first)
    user = kwargs.get("user")
    if user and isinstance(user, BotUser):
        return await generate_and_get_daily_challenge(user)

    lang = kwargs.get("language") or kwargs.get("primary_language") or kwargs.get("lang")
    exp = kwargs.get("experience")
    goal = kwargs.get("goal")
    if lang or exp or goal:
        return await generate_challenge_from_profile(lang or "unknown", exp or "unknown", goal or "general")

    raise TypeError("get_daily_challenge_compat expects a BotUser or language/experience/goal kwargs")


get_daily_challenge = get_daily_challenge_compat
