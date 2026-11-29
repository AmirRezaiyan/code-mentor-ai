from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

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


def onboarding_keyboard(step: str) -> ReplyKeyboardMarkup:
    rows = []
    if step == "experience":
        rows.append([
            KeyboardButton(text="🟢 تازه‌کار"),
            KeyboardButton(text="🟡 متوسط"),
            KeyboardButton(text="🔵 پیشرفته"),
        ])
    if step in {"experience", "goal"}:
        rows.append([KeyboardButton(text=BACK_BUTTON)])
    rows.append([KeyboardButton(text=CANCEL_BUTTON)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="پاسخت را بنویس",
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
