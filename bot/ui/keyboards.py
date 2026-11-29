from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot.onboarding_data import GOAL_OPTIONS, INCOME_CLARIFICATIONS, LANGUAGE_BUTTONS

DAILY_CHALLENGE_BUTTON = "🔥 چالش روز"
SUBMIT_SOLUTION_BUTTON = "📨 ارسال راه‌حل"
PROGRESS_BUTTON = "📈 پیشرفت من"
PROFILE_BUTTON = "👤 پروفایل من"
ADVICE_BUTTON = "🧠 راهنمای برنامه‌نویسی"
GITHUB_BUTTON = "🔎 توضیح مخزن"
DEBUG_BUTTON = "🛠 دستیار دیباگ"
HELP_BUTTON = "❔ راهنما"
CANCEL_BUTTON = "لغو عملیات"
BACK_BUTTON = "بازگشت"
OTHER_LANGUAGE_BUTTON = "➕ زبان دیگر"
CUSTOM_GOAL_BUTTON = "هدف شخصی"
MENU_BUTTONS = frozenset({
    DAILY_CHALLENGE_BUTTON,
    SUBMIT_SOLUTION_BUTTON,
    PROGRESS_BUTTON,
    PROFILE_BUTTON,
    ADVICE_BUTTON,
    GITHUB_BUTTON,
    DEBUG_BUTTON,
    HELP_BUTTON,
})


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=DAILY_CHALLENGE_BUTTON), KeyboardButton(text=SUBMIT_SOLUTION_BUTTON)],
            [KeyboardButton(text=PROGRESS_BUTTON), KeyboardButton(text=PROFILE_BUTTON)],
            [KeyboardButton(text=ADVICE_BUTTON), KeyboardButton(text=GITHUB_BUTTON)],
            [KeyboardButton(text=DEBUG_BUTTON), KeyboardButton(text=HELP_BUTTON)],
        ],
        resize_keyboard=True,
        input_field_placeholder="یک بخش را انتخاب کن",
    )


def onboarding_keyboard(step: str):
    if step == "experience":
        return experience_keyboard()
    rows = []
    if step == "language":
        rows.extend(
            [KeyboardButton(text=name) for name in LANGUAGE_BUTTONS[index:index + 2]]
            for index in range(0, len(LANGUAGE_BUTTONS), 2)
        )
        rows.append([KeyboardButton(text=OTHER_LANGUAGE_BUTTON)])
    if step == "goal":
        rows.extend(
            [KeyboardButton(text=label) for label, _ in GOAL_OPTIONS[index:index + 2]]
            for index in range(0, len(GOAL_OPTIONS), 2)
        )
        rows.append([KeyboardButton(text=CUSTOM_GOAL_BUTTON)])
    if step in {"experience", "goal", "language_custom"}:
        rows.append([KeyboardButton(text=BACK_BUTTON)])
    rows.append([KeyboardButton(text=CANCEL_BUTTON)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="گزینه‌ای انتخاب کن یا پاسخت را بنویس",
    )


def experience_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Junior", callback_data="onboarding:experience:junior"),
                InlineKeyboardButton(text="Mid", callback_data="onboarding:experience:mid"),
                InlineKeyboardButton(text="Senior", callback_data="onboarding:experience:senior"),
            ],
            [
                InlineKeyboardButton(text="بازگشت", callback_data="onboarding:back"),
                InlineKeyboardButton(text="لغو عملیات", callback_data="onboarding:cancel"),
            ],
        ]
    )


def language_confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="بله، زبان برنامه‌نویسی است", callback_data="onboarding:language:confirm")],
            [
                InlineKeyboardButton(text="بازگشت", callback_data="onboarding:language:back"),
                InlineKeyboardButton(text="لغو عملیات", callback_data="onboarding:cancel"),
            ],
        ]
    )


def goal_clarification_keyboard() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text=label) for label, _ in INCOME_CLARIFICATIONS[index:index + 2]]
        for index in range(0, len(INCOME_CLARIFICATIONS), 2)
    ]
    rows.extend([[KeyboardButton(text=BACK_BUTTON)], [KeyboardButton(text=CANCEL_BUTTON)]])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="یک مسیر را انتخاب کن")


def goal_retry_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 تلاش دوباره", callback_data="onboarding:goal:retry")],
            [InlineKeyboardButton(text="لغو عملیات", callback_data="onboarding:cancel")],
        ]
    )


def submission_keyboard() -> ReplyKeyboardMarkup:
    return cancel_keyboard("کد یا فایل راه‌حل را بفرست")


def cancel_keyboard(placeholder: str = "برای لغو، دکمه را بزن") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=CANCEL_BUTTON)]],
        resize_keyboard=True,
        input_field_placeholder=placeholder,
    )


def challenge_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💡 نمایش راهنما", callback_data="challenge:hint"),
                InlineKeyboardButton(text="📨 ارسال راه‌حل", callback_data="nav:submit"),
            ],
            [
                InlineKeyboardButton(text="📈 پیشرفت من", callback_data="nav:progress"),
                InlineKeyboardButton(text="🏠 منوی اصلی", callback_data="nav:menu"),
            ],
        ]
    )


def retry_keyboard(callback_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 تلاش دوباره", callback_data=callback_data)],
            [InlineKeyboardButton(text="🏠 منوی اصلی", callback_data="nav:menu")],
        ]
    )


def profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ ویرایش پروفایل", callback_data="profile:edit")]
        ]
    )
