import logging
from aiogram import Router
from aiogram.types import Message
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from asgiref.sync import sync_to_async
from django.db import IntegrityError, transaction

from bot.states import Onboarding
from bot.models import BotUser

logger = logging.getLogger(__name__)
router = Router()


@sync_to_async
def get_or_create_user_safe(from_user):
    """
    Safe get_or_create that handles race conditions.
    Returns (user, created_bool).
    """
    try:
        user = BotUser.objects.get(telegram_id=from_user.id)
        return user, False
    except BotUser.DoesNotExist:
        pass

    try:
        with transaction.atomic():
            user = BotUser.objects.create(
                telegram_id=from_user.id,
                username=getattr(from_user, "username", None),
            )
            return user, True
    except IntegrityError:
        user = BotUser.objects.get(telegram_id=from_user.id)
        return user, False


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext):
    """
    Smart behavior /start:
    - If user is newly created -> start onboarding
    - If user already exists and profile is incomplete -> continue/start onboarding
    - If user already exists and profile is complete -> welcome back (no state change)
    """
    user, created = await get_or_create_user_safe(message.from_user)
    logger.info("start called by %s created=%s", message.from_user.id, created)

    def profile_complete(u: BotUser) -> bool:
        return bool(u.primary_language and u.experience_level and u.goal)

    if created:
        await state.clear()
        await state.set_state(Onboarding.language)
        await message.answer(
            "👋 خوش اومدی!\n"
            "اول یک مورد بگو: با چه زبانی بیشتر کدنویسی می‌کنی؟\n"
            "مثال: Python، JavaScript، Go\n\n"
            "اگر آماده‌ای فقط اسم زبان رو بفرست."
        )
        return

    if not profile_complete(user):
        if not user.primary_language:
            await state.clear()
            await state.set_state(Onboarding.language)
            await message.answer(
                "👋 خوش اومدی دوباره!\n"
                "مشخصات پروفایلت کامل نیست — ابتدا زبان برنامه‌نویسی مورد علاقه‌ات رو بگو."
            )
            return
        if not user.experience_level:
            await state.clear()
            await state.set_state(Onboarding.experience)
            await message.answer(
                "👋 خوش اومدی دوباره!\n"
                "زبانت ثبت شده ✅\n"
                "حالا لطفاً سطح تجربه‌ات رو بگو: `junior`, `mid`, یا `senior`."
            )
            return
        if not user.goal:
            await state.clear()
            await state.set_state(Onboarding.goal)
            await message.answer(
                "👋 خوش اومدی دوباره!\n"
                "عالی! فقط هدف اصلی‌ات از برنامه‌نویسی رو بفرست."
            )
            return

    await message.answer(
        "👋 خوش اومدی دوباره! پروفایل شما قبلاً ثبت شده ✅\n"
        "برای دیدن پروفایل /profile و برای دریافت توصیه /advice رو بزن."
    )


@router.message(Command("restart_onboarding"))
async def restart_onboarding(message: Message, state: FSMContext):
    user, _ = await get_or_create_user_safe(message.from_user)
    await state.clear()
    await state.set_state(Onboarding.language)
    await message.answer(
        "🔁 Onboarding از اول شروع شد.\n"
        "لطفاً زبان برنامه‌نویسی مورد علاقه‌ات را وارد کن."
    )
