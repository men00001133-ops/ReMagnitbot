"""Yagona qidiruv: online marketlar, Instagram, internet do'konlar va Telegram kanallari."""

from __future__ import annotations

import asyncio
import html
import logging
from dataclasses import dataclass
from typing import Any

from .channel_service import ChannelPost
from .market_service import MarketService, Offer, extract_price

logger = logging.getLogger(__name__)

SOURCE_TIMEOUT_SECONDS = 15.0


@dataclass
class SearchResults:
    markets: dict[str, list[Offer] | None] | None = None  # None — sozlanmagan
    posts: list[ChannelPost] | None = None  # None — akkaunt ulanmagan
    channels_total: int = 0
    channels_ready: int = 0

    def context(self) -> str:
        """AI uchun topilgan ma'lumotlar."""
        lines: list[str] = []
        for name, offers in (self.markets or {}).items():
            for offer in offers or []:
                lines.append(f"[{name}] {offer.title} | narx: {offer.price or 'ko‘rsatilmagan'} | {offer.url}")
        for post in self.posts or []:
            text = " ".join(post.text.split())[:600]
            lines.append(f"[Telegram: {post.channel}, {post.date:%d.%m.%Y}] {text} | {post.url}")
        return "\n".join(lines)


class UnifiedSearch:
    """/search va mahsulot tahlili bir xil qidiruvdan foydalanadi."""

    def __init__(self, market_service: MarketService, account: Any) -> None:
        self.market_service = market_service
        self.account = account

    @staticmethod
    async def _safe(source: Any) -> Any:
        try:
            return await asyncio.wait_for(source, SOURCE_TIMEOUT_SECONDS)
        except Exception as exc:
            logger.warning("Qidiruv manbasi ishlamadi: %s", type(exc).__name__)
            return None

    async def search(self, query: str) -> SearchResults:
        channels = self.account.service

        async def nothing() -> None:
            return None

        markets, posts = await asyncio.gather(
            self._safe(self.market_service.search(query) if self.market_service.configured else nothing()),
            self._safe(channels.search(query) if channels else nothing()),
        )
        if channels and posts is None:
            posts = []
        return SearchResults(
            markets=markets,
            posts=posts,
            channels_total=len(channels.channels) if channels else 0,
            channels_ready=len(channels.joined) if channels else 0,
        )


def format_results(query: str, results: SearchResults) -> str:
    """Natijalarni Telegram HTML matniga aylantiradi (AI ishlatilmaydi, faqat topilganlar)."""
    lines = [f"🔎 <b>{html.escape(query)}</b> bo‘yicha narx va sotuvchilar", "", "📢 <b>Telegram kanallar</b>"]
    posts = results.posts
    if posts is None:
        lines.append("Kanal qidiruvi hali sozlanmagan.")
    else:
        if results.channels_ready < results.channels_total:
            lines.append(f"<i>{results.channels_total} kanaldan {results.channels_ready} tasi tekshirildi.</i>")
        if not results.channels_total:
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

    lines += ["", "🛒 <b>Online marketlar va do‘konlar</b>"]
    if results.markets is None:
        lines.append("Market qidiruvi hozircha mavjud emas.")
    else:
        missing = [name for name, offers in results.markets.items() if offers == []]
        for name, offers in results.markets.items():
            if offers is None:
                lines.append(f"\n<b>{name}:</b> hozir tekshirib bo‘lmadi")
            elif offers:
                lines.append(f"\n<b>{name}:</b>")
                for offer in offers:
                    price = f" — <b>{html.escape(offer.price)}</b>" if offer.price else ""
                    lines.append(f'• <a href="{html.escape(offer.url)}">{html.escape(offer.title[:90])}</a>{price}')
        if missing:
            lines.append(f"\nTopilmadi: {', '.join(missing)}")
    return "\n".join(lines)
