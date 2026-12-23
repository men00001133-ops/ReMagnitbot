"""Start, yordam va tarix buyruqlari uchun handlerlar."""

from __future__ import annotations

import html
import logging
import re

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot.database import Database
from bot.keyboards.inline import get_main_menu_keyboard

logger = logging.getLogger(__name__)
router = Router()

WELCOME_TEXT = (
    "🌸 <b>Assalomu alaykum, {name}!</b>\n\n"
    "Men <b>ReMagnit</b> — sizning shaxsiy skincare va makeup yordamchingizman.\n\n"
    "✨ <b>Nimalar qila olaman?</b>\n"
    "1️⃣ <b>Mahsulot tahlili:</b> Kosmetika rasmini yoki nomini yuboring — tarkibi, "
    "ingredientlar foydasi/zarari, xaridorlar fikrlari va qayerdan sotib olish mumkinligini chiqarib beraman.\n"
    "2️⃣ <b>Yuz / Teri tahlili:</b> Yuzingizning aniq rasmini yuboring — teri turingiz, "
    "asosiy holatlar va sizga mos kundalik parvarish rejasini tuzib beraman.\n\n"
    "📸 <i>Shunchaki rasm yoki mahsulot nomini yuboring — o‘zim hammasini avtomatik tushunaman!</i>"
)

HELP_TEXT = (
    "ℹ️ <b>ReMagnit botidan foydalanish qo‘llanmasi</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n\n"
    "🧴 <b>Mahsulot tahlili uchun:</b>\n"
    "• Mahsulot qutisi yoki idishining aniq rasmini yuboring (yozuvlari ko‘rinsa yanada yaxshi)\n"
    "• Yoki shunchaki nomini yozib yuboring (masalan: <i>CeraVe Moisturizing Cream</i>)\n\n"
    "✨ <b>Yuz / Teri tahlili uchun:</b>\n"
    "• Tabiiy yorug‘likda, filtrsiz va makiyaj kam bo‘lgan aniq rasm yuboring\n"
    "• Bot teri turi va holatini tahlil qilib, shaxsiy maslahat beradi\n\n"
    "⏳ <i>Himoya maqsadida so‘rovlar orasida qisqa tanaffus bo‘lishi mumkin.</i>"
)


async def send_long_html(
    message: Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    max_len: int = 3900,
) -> None:
    """Uzun HTML xabarni Telegram limitidan oshirmay bo'laklarga ajratib yuboradi."""
    chunks: list[str] = []
    remaining = text.strip()

    while len(remaining) > max_len:
        split_at = remaining.rfind("\n\n", 0, max_len)
        if split_at == -1:
            split_at = remaining.rfind("\n", 0, max_len)
        if split_at == -1:
            split_at = max_len
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()

    if remaining:
        chunks.append(remaining)

    for idx, chunk in enumerate(chunks):
        markup = reply_markup if idx == len(chunks) - 1 else None
        try:
            await message.answer(
                chunk,
                reply_markup=markup,
                disable_web_page_preview=True,
            )
        except TelegramBadRequest as exc:
            logger.warning("HTML parse xatoligi, oddiy matn sifatida yuborilmoqda: %s", exc)
            plain = re.sub(r"<[^>]+>", "", chunk)
            await message.answer(
                plain,
                parse_mode=None,
                reply_markup=markup,
                disable_web_page_preview=True,
            )


@router.message(Command("start"))
async def cmd_start(message: Message, db: Database) -> None:
    """Foydalanuvchini ro'yxatdan o'tkazadi va salomlashish xabarini yuboradi."""
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.full_name)
        safe_name = html.escape(user.first_name or "go‘zal")
    else:
        safe_name = "go‘zal"

    await message.answer(
        WELCOME_TEXT.format(name=safe_name),
        reply_markup=get_main_menu_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Yordam xabarini ko'rsatadi."""
    await message.answer(HELP_TEXT, reply_markup=get_main_menu_keyboard())


@router.message(Command("history"))
async def cmd_history(message: Message, db: Database) -> None:
    """Foydalanuvchining oxirgi so'rovlar tarixini chiqaradi."""
    if not message.from_user:
        return
    await _send_history(message, db, message.from_user.id)


async def _send_history(message: Message, db: Database, user_id: int) -> None:
    history = await db.get_user_history(user_id, limit=5)
    if not history:
        await message.answer(
            "📜 <b>So‘rovlar tarixi hozircha bo‘sh.</b>\n"
            "Biror mahsulot nomi, rasmi yoki yuzingiz rasmini yuboring!",
            reply_markup=get_main_menu_keyboard(),
        )
        return

    type_labels = {
        "product_text": "🧴 Mahsulot (matn)",
        "product_photo": "🧴 Mahsulot (rasm)",
        "face_photo": "✨ Yuz / Teri tahlili",
    }
    lines = ["📜 <b>Oxirgi so‘rovlaringiz:</b>\n"]
    for i, item in enumerate(history, start=1):
        label = type_labels.get(item["request_type"], "🔎 So‘rov")
        query = html.escape(item["query_text"] or "Rasm")
        date_str = str(item["created_at"])[:16]
        lines.append(f"{i}. <b>{label}</b>\n   📌 {query}\n   🕒 <i>{date_str}</i>")

    await message.answer("\n\n".join(lines), reply_markup=get_main_menu_keyboard())


@router.callback_query(F.data.startswith("menu:"))
async def handle_menu_callback(callback: CallbackQuery, db: Database) -> None:
    """Asosiy menyu tugmalarini boshqaradi."""
    action = (callback.data or "").split(":", 1)[1]
    await callback.answer()
    if not callback.message:
        return

    if action == "product":
        await callback.message.answer(
            "🧴 <b>Mahsulot tahlili</b>\n\n"
            "Kosmetika mahsulotining <b>rasmini</b> yoki <b>nomini</b> yuboring.\n"
            "Masalan: <i>The Ordinary Niacinamide 10% + Zinc 1%</i>"
        )
    elif action == "face":
        await callback.message.answer(
            "✨ <b>Yuz / Teri tahlili</b>\n\n"
            "Yuzingizning yorug‘ va aniq tushirilgan <b>rasmini</b> yuboring.\n"
            "<i>Maslahat: filtrsiz va tabiiy yorug‘likdagi rasm eng aniq natija beradi.</i>"
        )
    elif action == "help":
        await callback.message.answer(HELP_TEXT, reply_markup=get_main_menu_keyboard())
    elif action == "history":
        await _send_history(callback.message, db, callback.from_user.id)
    elif action == "new":
        await callback.message.answer(
            "🌸 Yangi tahlil uchun mahsulot rasmi, mahsulot nomi yoki yuzingiz rasmini yuboring!",
            reply_markup=get_main_menu_keyboard(),
        )
