import logging
import textwrap
from bot.ai.providers import ProviderManager
from asgiref.sync import sync_to_async
from bot.models import BotUser

from django.conf import settings
import time
import asyncio

logger = logging.getLogger(__name__)
_provider_manager = ProviderManager(provider_names=getattr(settings, "AI_PROVIDER_ORDER", ["gemini"]))

_rate_state = {}  
_RATE_CAPACITY = max(1, int(getattr(settings, "AI_RATE_LIMIT_PER_MINUTE", 30)))
_REFILL_INTERVAL = 60.0  

def _consume_token(telegram_id: int) -> bool:
    now = time.time()
    state = _rate_state.get(telegram_id)
    if state is None:
        state = {"tokens": _RATE_CAPACITY - 1, "last_refill": now}
        _rate_state[telegram_id] = state
        return True
    elapsed = now - state["last_refill"]
    if elapsed >= _REFILL_INTERVAL:
        state["tokens"] = _RATE_CAPACITY - 1
        state["last_refill"] = now
        return True
    if state["tokens"] > 0:
        state["tokens"] -= 1
        return True
    return False

def _build_prompt(user: BotUser) -> str:
    language = user.primary_language or "unknown"
    experience = user.experience_level or "unknown"
    goal = user.goal or "general"

    prompt = textwrap.dedent(f"""
    You are a concise senior software mentor. Given the user profile below, produce ONE short, practical coding advice (max 4 lines). No emojis or markdown. Keep it actionable.

    Language: {language}
    Experience: {experience}
    Goal: {goal}

    Advice:
    """).strip()
    return prompt

async def generate_user_advice(user: BotUser) -> str:
    if not _consume_token(user.telegram_id):
        logger.warning("Rate limit exceeded for user=%s", user.telegram_id)
        return "⚠️ محدودیت درخواست‌های هوش مصنوعی برای شما پر شده — چند دقیقه بعد دوباره امتحان کنید."

    prompt = _build_prompt(user)
    text = await _provider_manager.generate_with_fallback(prompt)
    return text
