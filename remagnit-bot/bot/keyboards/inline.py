"""Bot uchun inline klaviaturalar."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Asosiy menyu inline tugmalari."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🧴 Mahsulot tahlili",
                    callback_data="menu:product",
                ),
                InlineKeyboardButton(
                    text="✨ Yuz / Teri tahlili",
                    callback_data="menu:face",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📜 So‘rovlar tarixi",
                    callback_data="menu:history",
                ),
                InlineKeyboardButton(
                    text="ℹ️ Qanday ishlaydi?",
                    callback_data="menu:help",
                ),
            ],
        ]
    )


def get_after_analysis_keyboard() -> InlineKeyboardMarkup:
    """Tahlil natijasidan keyin ko'rsatiladigan qulay tugmalar."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔄 Yana tahlil qilish",
                    callback_data="menu:new",
                ),
                InlineKeyboardButton(
                    text="📜 Tarix",
                    callback_data="menu:history",
                ),
            ]
        ]
    )
