import os
import logging
from asgiref.sync import sync_to_async
from bot.ai.base import AIProvider

logger = logging.getLogger(__name__)

API_KEY = os.getenv("GEMINI_API_KEY")

_genai = None
_try_import_error = None
try:
    import google.generativeai as genai_module
    _genai = genai_module
except Exception as e1:
    try:
        from google import genai as genai_module2  
        _genai = genai_module2
    except Exception as e2:
        _try_import_error = (e1, e2)
        _genai = None

if _genai and API_KEY:
    try:
        configure = getattr(_genai, "configure", None)
        if callable(configure):
            configure(api_key=API_KEY)
    except Exception as exc:
        logger.exception("Failed to configure Gemini SDK: %s", exc)


class GeminiProvider(AIProvider):
    """
    A resilient Gemini wrapper:
    - try several common SDK call patterns
    - provide async-compatible `generate` and a helper `generate_advice`
    """

    def __init__(self, model: str | None = None):
        self.model = model or "gemini-2.5-flash"

    @sync_to_async
    def _generate_sync(self, prompt: str, timeout: int = 15) -> str:
        if _genai is None:
            logger.warning(
                "Gemini SDK not available (import failed). Import errors: %s",
                _try_import_error,
            )
            return (
                "⚠️ Gemini SDK is not installed or not importable on this machine.\n"
                "Run `pip install google-generativeai` and set GEMINI_API_KEY in your .env."
            )

        try:
            if hasattr(_genai, "generate_text"):
                try:
                    resp = _genai.generate_text(model=self.model, prompt=prompt)
                    return getattr(resp, "text", str(resp)).strip()
                except TypeError:
                    pass

            if hasattr(_genai, "Client"):
                try:
                    client = _genai.Client()
                    if hasattr(client, "models") and hasattr(client.models, "generate_content"):
                        try:
                            resp = client.models.generate_content(
                                model=self.model,
                                input=[{"role": "user", "content": prompt}],
                                temperature=0.4
                            )
                            return getattr(resp, "output_text", getattr(resp, "text", str(resp))).strip()
                        except TypeError:
                            resp = client.models.generate_content(model=self.model, contents=[{"text": prompt}])
                            return getattr(resp, "text", str(resp)).strip()
                except Exception as e:
                    logger.debug("client.models.generate_content attempt failed: %s", e)

            if hasattr(_genai, "GenerativeModel"):
                try:
                    model_obj = _genai.GenerativeModel(self.model)
                    if hasattr(model_obj, "generate_content"):
                        resp = model_obj.generate_content(prompt)
                        return getattr(resp, "text", str(resp)).strip()
                except Exception as e:
                    logger.debug("GenerativeModel.generate_content failed: %s", e)

            if hasattr(_genai, "generate"):
                try:
                    resp = _genai.generate(model=self.model, prompt=prompt)
                    return getattr(resp, "text", str(resp)).strip()
                except Exception as e:
                    logger.debug("genai.generate failed: %s", e)

            raise RuntimeError("No known generate method available on installed genai SDK")

        except Exception as exc:
            logger.exception("Gemini generation attempt failed: %s", exc)
            return (
                "⚠️ خطا در تولید پاسخ توسط Gemini رخ داد. لطفاً لاگ‌ها را بررسی کنید.\n"
                "اگر SDK رو نصب نکردی: `pip install google-generativeai`"
            )

    async def generate(self, prompt: str) -> str:
        return await self._generate_sync(prompt)

    async def generate_advice(self, profile: dict) -> str:
        prompt = (
            "You are a concise senior software mentor. Given the user profile below, "
            "produce ONE short, practical coding advice (max 4 lines). No emojis, no markdown.\n\n"
            f"Language: {profile.get('language')}\n"
            f"Experience: {profile.get('experience')}\n"
            f"Goal: {profile.get('goal')}\n\n"
            "Advice:"
        )
        return await self._generate_sync(prompt)
