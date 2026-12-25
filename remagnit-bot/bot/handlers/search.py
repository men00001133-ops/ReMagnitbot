"""/search — mahsulotni marketlar va Telegram kanallaridan qidirish."""

from __future__ import annotations

import html
import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.database import Database
from bot.handlers.start import BotStates, send_long_html
from bot.keyboards.inline import get_main_menu_keyboard
from bot.services.product_service import ProductService
from bot.services.search_service import format_results

logger = logging.getLogger(__name__)
router = Router()

SEARCH_PROMPT = (
    "🔎 <b>Mahsulot qidirish</b>\n\n"
    "Mahsulot nomini yozing. Men uni online marketlar va Telegram kanallaridan qidiraman.\n"
    "Masalan: <i>CeraVe krem</i>"
)


async def run_search(message: Message, query: str, product_service: ProductService, db: Database) -> None:
    query = query.strip()[:100]
    if len(query) < 2:
        await message.answer("Mahsulot nomini to‘liqroq yozing (kamida 2 ta belgi).")
        return

    status = await message.answer(f"🔎 <b>{html.escape(query)}</b> qidirilmoqda...")
    try:
        text = format_results(query, await product_service.search(query))
        if message.from_user:
            user = message.from_user
            await db.upsert_user(user.id, user.username, user.full_name)
            await db.log_request(user.id, "search", query, text)
        await status.delete()
        await send_long_html(message, text, reply_markup=get_main_menu_keyboard())
    except Exception as exc:
        logger.exception("Qidiruvda xatolik: %s", exc)
        await status.edit_text("😔 Qidiruvda xatolik yuz berdi. Birozdan so‘ng qayta urinib ko‘ring.")


@router.message(Command("search"))
async def cmd_search(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    product_service: ProductService,
    db: Database,
) -> None:
    await state.clear()
    if command.args:
        await run_search(message, command.args, product_service, db)
        return
    await state.set_state(BotStates.waiting_search)
    await message.answer(SEARCH_PROMPT)


@router.callback_query(F.data == "menu:search")
async def menu_search(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if callback.message:
        await state.set_state(BotStates.waiting_search)
        await callback.message.answer(SEARCH_PROMPT)


@router.message(BotStates.waiting_search, F.text & ~F.text.startswith("/"))
async def handle_search_text(
    message: Message,
    state: FSMContext,
    product_service: ProductService,
    db: Database,
) -> None:
    await state.clear()
    await run_search(message, message.text or "", product_service, db)
