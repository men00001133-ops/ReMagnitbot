"""Mahsulot tahlili: yagona qidiruv + AI."""

from __future__ import annotations

from .ai_service import AIService
from .search_service import SearchResults, UnifiedSearch


class ProductService:
    def __init__(self, ai_service: AIService, search: UnifiedSearch) -> None:
        self.ai_service = ai_service
        self.unified_search = search

    async def identify(self, text: str, previous: str = "") -> tuple[str, bool]:
        return await self.ai_service.identify_product(text, previous)

    async def search(self, product_name: str) -> SearchResults:
        return await self.unified_search.search(product_name.strip()[:100])

    async def analyze(
        self,
        product_name: str,
        image_bytes: bytes | None = None,
        question: str = "",
        followup: bool = False,
    ) -> str:
        return await self.ai_service.analyze_product(
            product_name=product_name or None,
            image_bytes=image_bytes,
            question=question,
            followup=followup,
        )
