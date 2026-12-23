"""Mahsulot narxlari, sotuvchilar va sharhlarni qidirish hamda tahlilni birlashtiruvchi servis."""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import quote_plus

import aiohttp
from bs4 import BeautifulSoup

from .ai_service import AIService

logger = logging.getLogger(__name__)

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "uz,ru;q=0.9,en;q=0.8",
}


class ProductService:
    """Mahsulotni internetdan qidirish va AI yordamida to'liq tahlil qilish servisi."""

    def __init__(self, ai_service: AIService) -> None:
        self.ai_service = ai_service

    async def _search_duckduckgo(
        self,
        session: aiohttp.ClientSession,
        query: str,
        max_results: int = 3,
    ) -> list[dict[str, str]]:
        """DuckDuckGo HTML orqali ochiq qidiruv natijalarini oladi."""
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        results: list[dict[str, str]] = []
        try:
            async with session.get(url, headers=REQUEST_HEADERS, timeout=aiohttp.ClientTimeout(total=7)) as resp:
                if resp.status != 200:
                    return results
                html_text = await resp.text()
        except Exception as exc:
            logger.debug("Qidiruvda xatolik (%s): %s", query, exc)
            return results

        soup = BeautifulSoup(html_text, "html.parser")
        for item in soup.select(".result")[:max_results]:
            title_el = item.select_one(".result__a")
            snippet_el = item.select_one(".result__snippet")
            if not title_el:
                continue
            href = title_el.get("href", "")
            title = title_el.get_text(" ", strip=True)
            snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
            if title and href:
                results.append({"title": title, "url": str(href), "snippet": snippet})
        return results

    async def gather_market_context(self, product_name: str) -> str:
        """
        Uzum Market, Telegram, Instagram, boshqa do'konlar va sharhlar bo'yicha
        ochiq qidiruv natijalarini parallel ravishda yig'adi.
        """
        clean_name = product_name.strip()
        if not clean_name:
            return ""

        queries = {
            "Uzum Market": f"site:uzum.uz {clean_name}",
            "Telegram kanallar/do'konlar": f"site:t.me {clean_name} kosmetika OR narx OR sotiladi",
            "Instagram": f"site:instagram.com {clean_name} uzbekistan OR tashkent OR narx",
            "Boshqa internet do'konlar": f"{clean_name} narx sotib olish uzbekistan",
            "Xaridorlar fikrlari": f"{clean_name} reviews OR otziv OR fikrlar",
        }

        async with aiohttp.ClientSession() as session:
            tasks = [self._search_duckduckgo(session, q, max_results=3) for q in queries.values()]
            all_results = await asyncio.gather(*tasks, return_exceptions=True)

        sections: list[str] = []
        for label, res in zip(queries.keys(), all_results):
            if isinstance(res, Exception) or not res:
                sections.append(f"[{label}]: Topilmadi")
                continue

            lines = [f"[{label}]:"]
            for entry in res:
                lines.append(
                    f"- Sarlavha: {entry['title']} | Havola: {entry['url']} | Ma'lumot: {entry['snippet']}"
                )
            sections.append("\n".join(lines))

        return "\n\n".join(sections)

    async def analyze_by_name(self, product_name: str) -> str:
        """Mahsulot nomi bo'yicha qidiruv va to'liq tahlilni bajaradi."""
        market_context = await self.gather_market_context(product_name)
        return await self.ai_service.analyze_product(
            product_name=product_name,
            image_bytes=None,
            market_context=market_context,
        )

    async def analyze_by_image(
        self,
        image_bytes: bytes,
        detected_name: str = "",
    ) -> str:
        """Mahsulot rasmi (va aniqlangan nomi) bo'yicha qidiruv va to'liq tahlilni bajaradi."""
        market_context = ""
        if detected_name:
            market_context = await self.gather_market_context(detected_name)
        return await self.ai_service.analyze_product(
            product_name=detected_name or None,
            image_bytes=image_bytes,
            market_context=market_context,
        )
