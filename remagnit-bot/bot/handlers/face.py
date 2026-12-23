"""Yuz va teri holatini tahlil qilish handleri."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import Message

from bot.database import Database
from bot.handlers.start import send_long_html
from bot.keyboards.inline import get_after_analysis_keyboard
from bot.services.ai_service import AIService

logger = logging.getLogger(__name__)
router = Router()


async def process_face_photo(
    message: Message,
    image_bytes: bytes,
    ai_service: AIService,
    db: Database,
) -> None:
    """Yuz rasmini AI orqali tahlil qilib, natijani foydalanuvchiga yuboradi."""
    status_msg = await message.answer("✨ Yuzingiz va teri holatingiz tahlil qilinmoqda, biroz kuting...")

    try:
        analysis = await ai_service.analyze_face(image_bytes)
        if message.from_user:
            await db.upsert_user(
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name,
            )
            await db.log_request(
                user_id=message.from_user.id,
                request_type="face_photo",
                query_text="Yuz rasmi",
                response_summary=analysis,
            )

        await status_msg.delete()
        await send_long_html(
            message,
            analysis,
            reply_markup=get_after_analysis_keyboard(),
        )
    except Exception as exc:
        logger.exception("Yuz tahlilida xatolik: %s", exc)
        await status_msg.edit_text(
            "😔 Kechirasiz, yuz rasmini tahlil qilishda texnik xatolik yuz berdi. "
            "Iltimos, yorug‘roq va aniqroq rasm bilan birozdan so‘ng qayta urinib ko‘ring."
        )
