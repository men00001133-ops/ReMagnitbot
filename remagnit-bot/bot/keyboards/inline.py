"""Bot uchun inline klaviaturalar."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Asosiy menyu inline tugmalari."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔎 Marketlar va kanallardan qidirish",
                    callback_data="menu:search",
                ),
            ],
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
                    text="⚖️ Solishtirish",
                    callback_data="menu:compare",
                ),
                InlineKeyboardButton(
                    text="🗓 Parvarish rejasi",
                    callback_data="menu:routine",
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
                    text="🔄 Yangi tahlil",
                    callback_data="menu:new",
                ),
                InlineKeyboardButton(
                    text="⚖️ Solishtirish",
                    callback_data="menu:compare",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🗓 Parvarish rejasi",
                    callback_data="menu:routine",
                ),
                InlineKeyboardButton(
                    text="📜 Tarix",
                    callback_data="menu:history",
                ),
            ],
        ]
    )


def get_skin_type_keyboard() -> InlineKeyboardMarkup:
    """Kundalik parvarish rejasi uchun teri turini tanlash tugmalari."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🌵 Quruq teri", callback_data="routine:Quruq"),
                InlineKeyboardButton(text="💧 Yog‘li teri", callback_data="routine:Yog‘li"),
            ],
            [
                InlineKeyboardButton(text="⚖️ Aralash teri", callback_data="routine:Aralash"),
                InlineKeyboardButton(text="🌸 Sezgir teri", callback_data="routine:Sezgir"),
            ],
            [
                InlineKeyboardButton(text="✨ Normal teri", callback_data="routine:Normal"),
                InlineKeyboardButton(text="🏠 Asosiy menyu", callback_data="menu:new"),
            ],
        ]
    )
