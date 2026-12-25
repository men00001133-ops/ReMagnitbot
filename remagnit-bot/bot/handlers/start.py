"""Start, menyu, buyruqlar, parvarish rejasi va tarix uchun handlerlar."""

from __future__ import annotations

import html
import logging
import re
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
)

from bot.database import Database
from bot.keyboards.inline import (
    get_after_analysis_keyboard,
    get_main_menu_keyboard,
    get_skin_type_keyboard,
)
from bot.services.ai_service import AIService

logger = logging.getLogger(__name__)
router = Router()


class BotStates(StatesGroup):
    """Foydalanuvchi tanlagan faol rejim holatlari."""

    waiting_product = State()
    waiting_face = State()
    waiting_compare = State()


ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "assets"
LOGO_IMAGE_PATH = ASSETS_DIR / "logo.jpg"
BEFORE_AFTER_IMAGE_PATH = ASSETS_DIR / "before_after.jpg"

INTRO_CAPTION = (
    "🌸 <b>Assalomu alaykum, {name}!</b>\n\n"
    "🧲 <b>ReMagnit</b> — yuz parvarishi va kosmetika xaridi bo‘yicha shaxsiy maslahatchingiz.\n\n"
    "✅ <b>Maqsadimiz oddiy.</b> Qaysi mahsulot teringizga mos kelishini, uni qanday ishlatishni "
    "va budjetingizga qaysi variant to‘g‘ri kelishini tushunishingizga yordam beramiz.\n\n"
    "🚫 Tavsiyalarimizda teringiz ehtiyoji va budjetingizga tayanamiz. "
    "Mahsulot bahosi va tavsiyasini pul evaziga o‘zgartirmaymiz.\n\n"
    "👤 Teringizga mos parvarishni tanlashda qiynalayapsizmi? "
    "Bepul konsultatsiya uchun botimizdan foydalaning: @ReMagnit_uzbot"
)

WELCOME_TEXT = (
    "✨ <b>Qanday yordam bera olaman?</b>\n\n"
    "📸 Shunchaki <b>mahsulot rasmi</b>, <b>mahsulot nomi</b> yoki <b>yuzingiz rasmini</b> yuboring — "
    "yoki quyidagi tugmalardan birini tanlang:"
)

HELP_TEXT = (
    "ℹ️ <b>ReMagnit botidan foydalanish qo‘llanmasi</b>\n"
    "━━━━━━━━━━━━━━━━━━━━\n\n"
    "🧴 <b>Mahsulot tahlili (/product):</b>\n"
    "• Mahsulot qutisi yoki idishining rasmini yuboring\n"
    "• Yoki nomini yozing, savol bilan ham bo‘ladi (<i>CeraVe krem quruq teriga mosmi?</i>)\n"
    "• Narxlarni Telegram kanallari va do‘konlardan topib beraman\n"
    "• Keyin davomini so‘rang: <i>homiladorlikda bo‘ladimi?</i>\n\n"
    "✨ <b>Yuz / Teri tahlili (/face):</b>\n"
    "• Tabiiy yorug‘likda, filtrsiz aniq rasm yuboring\n\n"
    "⚖️ <b>Solishtirish (/compare):</b>\n"
    "• Ikkita mahsulot nomini yozing (masalan: <i>CeraVe vs Cetaphil</i>)\n\n"
    "🗓 <b>Parvarish rejasi (/routine):</b>\n"
    "• Teri turingizni tanlang — tayyor reja oling\n\n"
    "📜 <b>Tarix (/history):</b> Oxirgi so‘rovlaringiz ro‘yxati"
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
async def cmd_start(message: Message, db: Database, state: FSMContext) -> None:
    """Foydalanuvchini ro'yxatdan o'tkazadi va logo + tanishtiruv rasmlari bilan salomlashadi."""
    await state.clear()
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.full_name)
        safe_name = html.escape(user.first_name or "go‘zal")
    else:
        safe_name = "go‘zal"

    intro_text = INTRO_CAPTION.format(name=safe_name)

    if LOGO_IMAGE_PATH.exists() and BEFORE_AFTER_IMAGE_PATH.exists():
        try:
            media = [
                InputMediaPhoto(media=FSInputFile(LOGO_IMAGE_PATH), caption=intro_text),
                InputMediaPhoto(media=FSInputFile(BEFORE_AFTER_IMAGE_PATH)),
            ]
            await message.answer_media_group(media=media)
            await message.answer(WELCOME_TEXT, reply_markup=get_main_menu_keyboard())
            return
        except Exception as exc:
            logger.warning("Start rasmlarini yuborishda xatolik: %s", exc)

    await message.answer(
        f"{intro_text}\n\n{WELCOME_TEXT}",
        reply_markup=get_main_menu_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message, state: FSMContext) -> None:
    """Yordam xabarini ko'rsatadi."""
    await state.clear()
    await message.answer(HELP_TEXT, reply_markup=get_main_menu_keyboard())


@router.message(Command("product", "search"))
async def cmd_product(message: Message, state: FSMContext) -> None:
    """Mahsulot tahlili rejimini yoqadi."""
    await state.set_state(BotStates.waiting_product)
    await message.answer(
        "🧴 <b>Mahsulot tahlili rejimi</b>\n\n"
        "Kosmetika mahsulotining <b>rasmini</b> yoki <b>nomini</b> yuboring.\n"
        "Masalan: <i>The Ordinary Niacinamide 10% + Zinc 1%</i>"
    )


@router.message(Command("face"))
async def cmd_face(message: Message, state: FSMContext) -> None:
    """Yuz va teri tahlili rejimini yoqadi."""
    await state.set_state(BotStates.waiting_face)
    await message.answer(
        "✨ <b>Yuz / Teri tahlili rejimi</b>\n\n"
        "Yuzingizning yorug‘ va aniq tushirilgan <b>rasmini</b> yuboring.\n"
        "<i>Maslahat: filtrsiz va tabiiy yorug‘likdagi rasm eng aniq natija beradi.</i>"
    )


@router.message(Command("compare"))
async def cmd_compare(message: Message, state: FSMContext) -> None:
    """Ikki mahsulotni solishtirish rejimini yoqadi."""
    await state.set_state(BotStates.waiting_compare)
    await message.answer(
        "⚖️ <b>Mahsulotlarni solishtirish</b>\n\n"
        "Taqqoslamoqchi bo‘lgan ikkita mahsulot nomini yozib yuboring.\n"
        "Masalan: <i>CeraVe Moisturizing Cream vs Cetaphil Moisturizing Cream</i>"
    )


@router.message(Command("routine"))
async def cmd_routine(message: Message, state: FSMContext) -> None:
    """Kundalik parvarish rejasi uchun teri turi tanlash menyusini chiqaradi."""
    await state.clear()
    await message.answer(
        "🗓 <b>Kunlik parvarish rejasi</b>\n\n"
        "Teri turingizni tanlang — sizga mos ertalabki va kechki parvarish rejasini tuzib beraman:",
        reply_markup=get_skin_type_keyboard(),
    )


@router.message(Command("history"))
async def cmd_history(message: Message, db: Database, state: FSMContext) -> None:
    """Foydalanuvchining oxirgi so'rovlar tarixini chiqaradi."""
    await state.clear()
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
        "compare": "⚖️ Solishtirish",
        "search": "🔎 Qidiruv",
        "routine": "🗓 Parvarish rejasi",
    }
    lines = ["📜 <b>Oxirgi so‘rovlaringiz:</b>\n"]
    for i, item in enumerate(history, start=1):
        label = type_labels.get(item["request_type"], "🔎 So‘rov")
        query = html.escape(item["query_text"] or "Rasm")
        date_str = str(item["created_at"])[:16]
        lines.append(f"{i}. <b>{label}</b>\n   📌 {query}\n   🕒 <i>{date_str}</i>")

    await message.answer("\n\n".join(lines), reply_markup=get_main_menu_keyboard())


@router.callback_query(F.data.startswith("menu:"))
async def handle_menu_callback(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    """Asosiy menyu tugmalarini boshqaradi."""
    action = (callback.data or "").split(":", 1)[1]
    await callback.answer()
    if not callback.message:
        return

    if action in ("product", "search"):
        await state.set_state(BotStates.waiting_product)
        await callback.message.answer(
            "🧴 <b>Mahsulot tahlili va narxlar</b>\n\n"
            "Kosmetika mahsulotining <b>rasmini</b> yoki <b>nomini</b> yuboring.\n"
            "Masalan: <i>The Ordinary Niacinamide 10% + Zinc 1%</i>"
        )
    elif action == "face":
        await state.set_state(BotStates.waiting_face)
        await callback.message.answer(
            "✨ <b>Yuz / Teri tahlili</b>\n\n"
            "Yuzingizning yorug‘ va aniq tushirilgan <b>rasmini</b> yuboring.\n"
            "<i>Maslahat: filtrsiz va tabiiy yorug‘likdagi rasm eng aniq natija beradi.</i>"
        )
    elif action == "compare":
        await state.set_state(BotStates.waiting_compare)
        await callback.message.answer(
            "⚖️ <b>Mahsulotlarni solishtirish</b>\n\n"
            "Taqqoslamoqchi bo‘lgan ikkita mahsulot nomini yozib yuboring.\n"
            "Masalan: <i>CeraVe Moisturizing Cream vs La Roche-Posay Lipikar</i>"
        )
    elif action == "routine":
        await state.clear()
        await callback.message.answer(
            "🗓 <b>Kunlik parvarish rejasi</b>\n\n"
            "Teri turingizni tanlang:",
            reply_markup=get_skin_type_keyboard(),
        )
    elif action == "help":
        await state.clear()
        await callback.message.answer(HELP_TEXT, reply_markup=get_main_menu_keyboard())
    elif action == "history":
        await state.clear()
        await _send_history(callback.message, db, callback.from_user.id)
    elif action == "new":
        await state.clear()
        await callback.message.answer(
            "🌸 Yangi tahlil uchun mahsulot rasmi, mahsulot nomi yoki yuzingiz rasmini yuboring!",
            reply_markup=get_main_menu_keyboard(),
        )


@router.callback_query(F.data.startswith("routine:"))
async def handle_routine_callback(
    callback: CallbackQuery,
    ai_service: AIService,
    db: Database,
    state: FSMContext,
) -> None:
    """Tanlangan teri turi uchun kundalik parvarish rejasini tuzadi."""
    await state.clear()
    skin_type = (callback.data or "").split(":", 1)[1]
    await callback.answer()
    if not callback.message:
        return

    status_msg = await callback.message.answer(
        f"🗓 <b>{html.escape(skin_type)}</b> teri turi uchun parvarish rejasi tuzilmoqda..."
    )
    try:
        plan = await ai_service.build_routine(skin_type)
        await db.upsert_user(
            callback.from_user.id,
            callback.from_user.username,
            callback.from_user.full_name,
        )
        await db.log_request(
            user_id=callback.from_user.id,
            request_type="routine",
            query_text=f"{skin_type} teri",
            response_summary=plan,
        )
        await status_msg.delete()
        await send_long_html(
            callback.message,
            plan,
            reply_markup=get_after_analysis_keyboard(),
        )
    except Exception as exc:
        logger.exception("Parvarish rejasini tuzishda xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, parvarish rejasini tuzishda texnik xatolik yuz berdi. Birozdan so‘ng qayta urinib ko‘ring."
        )
