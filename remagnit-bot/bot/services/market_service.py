"""Online marketlardan mahsulot qidirish (Serper.dev Google qidiruvi orqali).

Uzum va boshqa marketlar serverdan to'g'ridan-to'g'ri so'rovlarni bloklaydi,
shuning uchun ularning sahifalari Google indeksi orqali qidiriladi.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import aiohttp

logger = logging.getLogger(__name__)

SERPER_URL = "https://google.serper.dev/search"

MARKETS: dict[str, str] = {
    "Uzum Market": "uzum.uz",
    "Olcha": "olcha.uz",
    "Asaxiy": "asaxiy.uz",
    "Yandex Market": "market.yandex.uz",
    "OLX": "olx.uz",
    "Instagram": "instagram.com",
    "Boshqa do‘konlar": "",  # sayt cheklovisiz umumiy qidiruv
}
CACHE_SECONDS = 600

PRICE_RE = re.compile(
    r"\d{1,3}(?:[ \u00a0.,]\d{3})+\s*(?:so['‘’ʻ`]?m|сум|сўм|UZS)|\d{4,}\s*(?:so['‘’ʻ`]?m|сум|сўм|UZS)"
    r"|\d{2,4}\s*(?:ming|минг)(?:\s*(?:so['‘’ʻ`]?m|сум|сўм))?",
    re.IGNORECASE,
)
# Valyutasiz yozilgan narx: "Narxi: 189.000"
LABELED_PRICE_RE = re.compile(
    r"(?:narxi?|цена|нархи?)\s*[:\-–—]?\s*(\d{1,3}(?:[ \u00a0.,]\d{3})+|\d{4,})", re.IGNORECASE
)


@dataclass
class Offer:
    title: str
    url: str
    price: str = ""


def extract_price(text: str) -> str:
    """Matndan so'mdagi narxni ajratadi; topilmasa bo'sh satr."""
    match = PRICE_RE.search(text or "")
    if match:
        return match.group(0).strip()
    labeled = LABELED_PRICE_RE.search(text or "")
    return labeled.group(1) if labeled else ""


def _on_domain(url: str, domain: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == domain or host.endswith(f".{domain}")


class MarketService:
    """Har bir marketdan mahsulot takliflarini parallel qidiradi."""

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("SERPER_API_KEY", "")).strip()
        self._cache: dict[tuple[str, int], tuple[float, dict[str, list[Offer] | None]]] = {}

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def check_key(self, key: str) -> bool:
        """Kalit ishlashini bitta sinov so'rovi bilan tekshiradi."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    SERPER_URL,
                    headers={"X-API-KEY": key},
                    json={"q": "test"},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    return resp.status == 200
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return False

    async def _search_market(
        self, session: aiohttp.ClientSession, query: str, domain: str, limit: int
    ) -> list[Offer]:
        async with session.post(
            SERPER_URL,
            headers={"X-API-KEY": self.api_key},
            json={"q": f"site:{domain} {query}" if domain else f"{query} narxi sotib olish", "gl": "uz", "num": 10},
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            resp.raise_for_status()
            data = await resp.json()

        offers: list[Offer] = []
        for item in data.get("organic", []):
            url = str(item.get("link", ""))
            title = str(item.get("title", "")).strip()
            listed = any(d and _on_domain(url, d) for d in MARKETS.values())
            if not title or not (_on_domain(url, domain) if domain else not listed):
                continue
            price = extract_price(f"{title} {item.get('snippet', '')}")
            offers.append(Offer(title=title, url=url, price=price))
            if len(offers) >= limit:
                break
        return offers

    async def search(self, query: str, limit: int = 3) -> dict[str, list[Offer] | None]:
        """Market nomi -> takliflar. None — o'sha marketni tekshirib bo'lmadi."""
        key = (" ".join(query.lower().split()), limit)
        cached = self._cache.get(key)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        async with aiohttp.ClientSession() as session:
            results = await asyncio.gather(
                *(self._search_market(session, query, d, limit) for d in MARKETS.values()),
                return_exceptions=True,
            )
        found: dict[str, list[Offer] | None] = {}
        for name, result in zip(MARKETS, results):
            if isinstance(result, BaseException):
                logger.warning("%s qidiruvida xatolik: %s", name, result)
                found[name] = None
            else:
                found[name] = result
        if None not in found.values():
            if len(self._cache) >= 500:
                self._cache.clear()
            self._cache[key] = (time.monotonic(), found)
        return found
