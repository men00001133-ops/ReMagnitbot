"""Mahsulot tahlili, solishtirish va yuborilgan rasmlarni yo'naltirish handlerlari."""

from __future__ import annotations

import asyncio
import html
import io
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.database import Database
from bot.handlers.face import process_face_photo
from bot.handlers.start import BotStates, send_long_html
from bot.keyboards.inline import get_after_analysis_keyboard, get_main_menu_keyboard
from bot.services.ai_service import AIService
from bot.services.product_service import ProductService
from bot.services.search_service import format_results

logger = logging.getLogger(__name__)
router = Router()

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


async def _analyze_and_send(
    message: Message,
    name: str,
    product_service: ProductService,
    image_bytes: bytes | None = None,
    question: str = "",
    followup: bool = False,
) -> str:
    """
    Qidiruv va AI tahlili parallel ishlaydi: narxlar tayyor bo'lishi bilan yuboriladi,
    keyin tahlil. Davomiy savolda narxlar qayta yuborilmaydi.
    """
    task = asyncio.create_task(product_service.analyze(name, image_bytes, question, followup))
    try:
        if name and not followup:
            await send_long_html(message, format_results(name, await product_service.search(name)))
        await message.bot.send_chat_action(message.chat.id, "typing")
        analysis = await task
    finally:
        task.cancel()
    await send_long_html(message, analysis, reply_markup=get_after_analysis_keyboard())
    return analysis


async def _download_image_bytes(bot: Bot, message: Message) -> bytes:
    """Telegram xabaridagi rasm (photo yoki rasm-fayl) baytlarini yuklab oladi."""
    if message.photo:
        file_obj = message.photo[-1]
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        file_obj = message.document
    else:
        return b""

    if file_obj.file_size and file_obj.file_size > MAX_IMAGE_SIZE_BYTES:
        raise ValueError("IMAGE_TOO_LARGE")

    buffer = io.BytesIO()
    await bot.download(file_obj, destination=buffer)
    return buffer.getvalue()


@router.message(F.photo | (F.document & F.document.mime_type.startswith("image/")))
async def handle_photo(
    message: Message,
    bot: Bot,
    ai_service: AIService,
    product_service: ProductService,
    db: Database,
    state: FSMContext,
) -> None:
    """
    Foydalanuvchi rasm (yoki siqilmagan rasm-fayl) yuborganda uni qayta ishlaydi.
    Agar foydalanuvchi oldindan rejim tanlagan bo'lsa, to'g'ridan-to'g'ri o'sha rejimga yo'naltiradi;
    aks holda AI yordamida avtomatik tasniflaydi.
    """
    current_state = await state.get_state()
    await state.clear()

    detect_msg = await message.answer("🔍 Rasm ko‘rib chiqilmoqda...")

    try:
        image_bytes = await _download_image_bytes(bot, message)
        if not image_bytes:
            await detect_msg.edit_text("😔 Rasmni yuklab bo‘lmadi. Iltimos, qayta yuboring.")
            return

        if current_state == BotStates.waiting_face.state:
            await detect_msg.delete()
            await process_face_photo(message, image_bytes, ai_service, db)
            return

        if current_state == BotStates.waiting_product.state:
            found = await ai_service.classify_image(image_bytes)
            await detect_msg.delete()
            await _process_product_photo(
                message=message,
                image_bytes=image_bytes,
                detected_name=found.get("product_name", ""),
                product_service=product_service,
                db=db,
                state=state,
            )
            return

        classification = await ai_service.classify_image(image_bytes)
        category = classification.get("category", "other")
        detected_name = classification.get("product_name", "")

        await detect_msg.delete()

        if category == "error":
            await message.answer(
                "😔 Hozir AI servisiga ulanishda vaqtinchalik uzilish bo‘ldi. "
                "Iltimos, bir necha soniyadan so‘ng qayta urinib ko‘ring.",
                reply_markup=get_main_menu_keyboard(),
            )
            return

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
                state=state,
            )
            return

        await message.answer(
            "🤔 Kechirasiz, bu rasmda kosmetika mahsuloti yoki yuz aniq ko‘rinmadi.\n\n"
            "💡 <i>Maslahat:</i> Agar rasm mahsulot yoki yuz bo‘lsa-yu, bot ajrata olmagan bo‘lsa — "
            "pastdagi <b>🧴 Mahsulot tahlili</b> yoki <b>✨ Yuz / Teri tahlili</b> tugmasini bosib, "
            "keyin rasmni yuboring.",
            reply_markup=get_main_menu_keyboard(),
        )
    except ValueError as exc:
        if str(exc) == "IMAGE_TOO_LARGE":
            await detect_msg.edit_text(
                "📏 Rasm hajmi juda katta (10 MB dan oshmasligi kerak). "
                "Iltimos, kichikroq yoki siqilgan rasm yuboring."
            )
            return
        raise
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
    state: FSMContext,
) -> None:
    """Mahsulot rasmini tahlil qilib, natijani yuboradi."""
    caption = (message.caption or "").strip()
    search_name = detected_name or caption
    label = f" (<b>{html.escape(search_name)}</b>)" if search_name else ""
    status_msg = await message.answer(
        f"🧴 Mahsulot{label} tahlil qilinmoqda, tarkib va narxlar tekshirilmoqda..."
    )

    try:
        analysis = await _analyze_and_send(message, search_name[:100], product_service, image_bytes, caption)
        await state.update_data(last_product=search_name[:100])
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
    except Exception as exc:
        logger.exception("Mahsulot rasmini tahlil qilishda xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, mahsulotni tahlil qilishda xatolik yuz berdi. "
            "Mahsulot nomini yozib yuborishga harakat qilib ko‘ring."
        )


@router.message(BotStates.waiting_compare, F.text & ~F.text.startswith("/"))
async def handle_compare_text(
    message: Message,
    ai_service: AIService,
    db: Database,
    state: FSMContext,
) -> None:
    """Ikki mahsulotni solishtirish so'rovini bajaradi."""
    await state.clear()
    query = (message.text or "").strip()
    if len(query) < 4:
        await message.answer(
            "⚖️ Iltimos, ikkita mahsulot nomini yozing. Masalan: <i>CeraVe vs Cetaphil</i>"
        )
        return

    status_msg = await message.answer(
        f"⚖️ <b>{html.escape(query)}</b> bo‘yicha tarkib va xususiyatlar solishtirilmoqda..."
    )

    try:
        comparison = await ai_service.compare_products(query)
        if message.from_user:
            await db.upsert_user(
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name,
            )
            await db.log_request(
                user_id=message.from_user.id,
                request_type="compare",
                query_text=query,
                response_summary=comparison,
            )

        await status_msg.delete()
        await send_long_html(
            message,
            comparison,
            reply_markup=get_after_analysis_keyboard(),
        )
    except Exception as exc:
        logger.exception("Mahsulotlarni solishtirishda xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, solishtirishda texnik xatolik yuz berdi. Birozdan so‘ng qayta urinib ko‘ring."
        )


@router.message(F.text & ~F.text.startswith("/"))
async def handle_product_text(
    message: Message,
    product_service: ProductService,
    db: Database,
    state: FSMContext,
) -> None:
    """Mahsulot nomi, u haqidagi savol yoki oldingi mahsulot bo'yicha davomiy savol."""
    previous = (await state.get_data()).get("last_product", "")
    await state.clear()
    query = (message.text or "").strip()
    if len(query) < 2:
        await message.answer(
            "🌸 Iltimos, mahsulot nomini to‘liqroq yozing (kamida 2 ta belgi)."
        )
        return

    status_msg = await message.answer(
        f"🧴 <b>{html.escape(query)}</b> — javob tayyorlanmoqda..."
    )

    try:
        name, followup = await product_service.identify(query, previous)
        analysis = await _analyze_and_send(
            message, name, product_service, question=query, followup=followup
        )
        await state.update_data(last_product=name or previous)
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
    except Exception as exc:
        logger.exception("Mahsulot matnini tahlil qilishda xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, mahsulot haqida ma’lumot olishda texnik xatolik yuz berdi. "
            "Iltimos, birozdan so‘ng qayta urinib ko‘ring."
        )
