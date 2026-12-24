"""/search — mahsulotni marketlar va Telegram kanallaridan qidirish."""

from __future__ import annotations

import asyncio
import html
import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.database import Database
from bot.handlers.start import BotStates, send_long_html
from bot.keyboards.inline import get_main_menu_keyboard
from bot.services.account_service import AccountManager
from bot.services.channel_service import ChannelPost, ChannelService
from bot.services.market_service import MarketService, Offer, extract_price

logger = logging.getLogger(__name__)
router = Router()

SEARCH_PROMPT = (
    "🔎 <b>Mahsulot qidirish</b>\n\n"
    "Mahsulot nomini yozing. Men uni online marketlar va Telegram kanallaridan qidiraman.\n"
    "Masalan: <i>CeraVe krem</i>"
)


def format_results(
    query: str,
    markets: dict[str, list[Offer] | None] | None,
    posts: list[ChannelPost] | None,
    channels_total: int = 0,
    channels_ready: int = 0,
) -> str:
    """Natijalarni Telegram HTML matniga aylantiradi (AI ishlatilmaydi, faqat topilganlar)."""
    lines = [f"🔎 <b>{html.escape(query)}</b> bo‘yicha natijalar", "", "🛒 <b>Online marketlar</b>"]
    if markets is None:
        lines.append("Market qidiruvi hali sozlanmagan.")
    else:
        for name, offers in markets.items():
            if offers is None:
                lines.append(f"\n<b>{name}:</b> hozir tekshirib bo‘lmadi")
                continue
            if not offers:
                lines.append(f"\n<b>{name}:</b> topilmadi")
                continue
            lines.append(f"\n<b>{name}:</b>")
            for offer in offers:
                price = f" — <b>{html.escape(offer.price)}</b>" if offer.price else ""
                lines.append(f'• <a href="{html.escape(offer.url)}">{html.escape(offer.title[:90])}</a>{price}')

    lines += ["", "📢 <b>Telegram kanallar</b>"]
    if posts is None:
        lines.append("Kanal qidiruvi hali sozlanmagan.")
    else:
        if channels_ready < channels_total:
            lines.append(f"<i>{channels_total} kanaldan {channels_ready} tasi tekshirildi.</i>")
        if not channels_total:
            lines.append("Kanallar ro‘yxati hali bo‘sh.")
        elif not posts:
            lines.append("Kanallardan topilmadi.")
        for post in posts:
            snippet = " ".join(post.text.split())
            if len(snippet) > 220:
                snippet = snippet[:220] + "…"
            price = extract_price(post.text)
            price_line = f"\n💰 {html.escape(price)}" if price else ""
            lines.append(
                f"\n<b>{html.escape(post.channel)}</b> · {post.date:%d.%m.%Y}"
                f"{price_line}\n{html.escape(snippet)}\n"
                f'<a href="{html.escape(post.url)}">Postni ochish</a>'
            )
    return "\n".join(lines)


async def run_search(
    message: Message,
    query: str,
    market_service: MarketService,
    channel_service: ChannelService | None,
    db: Database,
) -> None:
    query = query.strip()[:100]
    if len(query) < 2:
        await message.answer("Mahsulot nomini to‘liqroq yozing (kamida 2 ta belgi).")
        return

    status = await message.answer(f"🔎 <b>{html.escape(query)}</b> qidirilmoqda...")
    try:
        async def nothing() -> None:
            return None

        markets, posts = await asyncio.gather(
            market_service.search(query) if market_service.configured else nothing(),
            channel_service.search(query) if channel_service else nothing(),
        )
        text = format_results(
            query,
            markets,
            posts,
            channels_total=len(channel_service.channels) if channel_service else 0,
            channels_ready=len(channel_service.joined) if channel_service else 0,
        )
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
    market_service: MarketService,
    account: AccountManager,
    db: Database,
) -> None:
    await state.clear()
    if command.args:
        await run_search(message, command.args, market_service, account.service, db)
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
    market_service: MarketService,
    account: AccountManager,
    db: Database,
) -> None:
    await state.clear()
    await run_search(message, message.text or "", market_service, account.service, db)
