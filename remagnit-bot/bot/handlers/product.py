"""Mahsulot tahlili va yuborilgan rasmlarni avtomatik yo'naltirish handlerlari."""

from __future__ import annotations

import html
import io
import logging

from aiogram import Bot, F, Router
from aiogram.types import Message

from bot.database import Database
from bot.handlers.face import process_face_photo
from bot.handlers.start import send_long_html
from bot.keyboards.inline import get_after_analysis_keyboard, get_main_menu_keyboard
from bot.services.ai_service import AIService
from bot.services.product_service import ProductService

logger = logging.getLogger(__name__)
router = Router()


async def _download_photo_bytes(bot: Bot, message: Message) -> bytes:
    """Telegram xabaridagi eng sifatli rasmni bayt ko'rinishida yuklab oladi."""
    if not message.photo:
        return b""
    photo = message.photo[-1]
    buffer = io.BytesIO()
    await bot.download(photo, destination=buffer)
    return buffer.getvalue()


@router.message(F.photo)
async def handle_photo(
    message: Message,
    bot: Bot,
    ai_service: AIService,
    product_service: ProductService,
    db: Database,
) -> None:
    """
    Foydalanuvchi rasm yuborganda uni avtomatik tasniflaydi:
    - Mahsulot bo'lsa -> mahsulot tahlili
    - Yuz bo'lsa -> yuz/teri tahlili
    - Boshqa rasm bo'lsa -> muloyim tushuntirish
    """
    detect_msg = await message.answer("🔍 Rasm ko‘rib chiqilmoqda...")

    try:
        image_bytes = await _download_photo_bytes(bot, message)
        if not image_bytes:
            await detect_msg.edit_text("😔 Rasmni yuklab bo‘lmadi. Iltimos, qayta yuboring.")
            return

        classification = await ai_service.classify_image(image_bytes)
        category = classification.get("category", "other")
        detected_name = classification.get("product_name", "")

        await detect_msg.delete()

        if category == "face":
            await process_face_photo(message, image_bytes, ai_service, db)
            return

        if category == "product":
            await _process_product_photo(
                message=message,
                image_bytes=image_bytes,
                detected_name=detected_name,
                product_service=product_service,
                db=db,
            )
            return

        await message.answer(
            "🤔 Kechirasiz, bu rasmda kosmetika mahsuloti yoki yuz aniq ko‘rinmadi.\n\n"
            "Iltimos:\n"
            "• Mahsulot tahlili uchun — kosmetika nomi aniq ko‘ringan rasm yoki nomini yuboring\n"
            "• Teri tahlili uchun — yuzingizning yorug‘ va aniq rasmini yuboring",
            reply_markup=get_main_menu_keyboard(),
        )
    except Exception as exc:
        logger.exception("Rasmni qayta ishlashda xatolik: %s", exc)
        try:
            await detect_msg.edit_text(
                "😔 Rasmni qayta ishlashda kutilmagan xatolik yuz berdi. Birozdan so‘ng qayta urinib ko‘ring."
            )
        except Exception:
            await message.answer(
                "😔 Rasmni qayta ishlashda kutilmagan xatolik yuz berdi. Birozdan so‘ng qayta urinib ko‘ring."
            )


async def _process_product_photo(
    message: Message,
    image_bytes: bytes,
    detected_name: str,
    product_service: ProductService,
    db: Database,
) -> None:
    """Mahsulot rasmini tahlil qilib, natijani yuboradi."""
    caption = (message.caption or "").strip()
    search_name = caption or detected_name
    label = f" (<b>{html.escape(search_name)}</b>)" if search_name else ""
    status_msg = await message.answer(
        f"🧴 Mahsulot{label} tahlil qilinmoqda, tarkib va narxlar tekshirilmoqda..."
    )

    try:
        analysis = await product_service.analyze_by_image(
            image_bytes=image_bytes,
            detected_name=search_name,
        )
        if message.from_user:
            await db.upsert_user(
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name,
            )
            await db.log_request(
                user_id=message.from_user.id,
                request_type="product_photo",
                query_text=search_name or "Mahsulot rasmi",
                response_summary=analysis,
            )

        await status_msg.delete()
        await send_long_html(
            message,
            analysis,
            reply_markup=get_after_analysis_keyboard(),
        )
    except Exception as exc:
        logger.exception("Mahsulot rasmini tahlil qilishda xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, mahsulotni tahlil qilishda xatolik yuz berdi. "
            "Mahsulot nomini yozib yuborishga harakat qilib ko‘ring."
        )


@router.message(F.text & ~F.text.startswith("/"))
async def handle_product_text(
    message: Message,
    product_service: ProductService,
    db: Database,
) -> None:
    """Foydalanuvchi yuborgan matnli mahsulot nomini tahlil qiladi."""
    query = (message.text or "").strip()
    if len(query) < 2:
        await message.answer(
            "🌸 Iltimos, mahsulot nomini to‘liqroq yozing (kamida 2 ta belgi)."
        )
        return

    status_msg = await message.answer(
        f"🧴 <b>{html.escape(query)}</b> bo‘yicha tarkib, fikrlar va narxlar qidirilmoqda..."
    )

    try:
        analysis = await product_service.analyze_by_name(query)
        if message.from_user:
            await db.upsert_user(
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name,
            )
            await db.log_request(
                user_id=message.from_user.id,
                request_type="product_text",
                query_text=query,
                response_summary=analysis,
            )

        await status_msg.delete()
        await send_long_html(
            message,
            analysis,
            reply_markup=get_after_analysis_keyboard(),
        )
    except Exception as exc:
        logger.exception("Mahsulot matnini tahlil qilishda xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, mahsulot haqida ma’lumot olishda texnik xatolik yuz berdi. "
            "Iltimos, birozdan so‘ng qayta urinib ko‘ring."
        )
