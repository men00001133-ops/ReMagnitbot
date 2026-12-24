"""Market va kanal qidiruvi testlari (tarmoqsiz)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from bot.handlers.search import format_results
from bot.services.channel_service import ChannelService, parse_channels
from bot.services.market_service import Offer, _on_domain, extract_price


def test_parse_channels() -> None:
    raw = "@shop_uz, https://t.me/beauty/12\nt.me/+AbCd123 https://t.me/joinchat/Zz9 shop_uz"
    assert parse_channels(raw) == [
        ("public", "shop_uz"),
        ("public", "beauty"),
        ("invite", "AbCd123"),
        ("invite", "Zz9"),
    ]


def test_price_and_domain() -> None:
    assert extract_price("Narxi: 189 000 so'm, yetkazib berish") == "189 000 so'm"
    assert extract_price("Цена 95000 сум") == "95000 сум"
    assert extract_price("50 ml krem") == ""
    assert _on_domain("https://uzum.uz/uz/product/x", "uzum.uz")
    assert not _on_domain("https://fakeuzum.uz/x", "uzum.uz")


def test_channel_search_builds_links_newest_first() -> None:
    def msg(i: int, day: int) -> SimpleNamespace:
        return SimpleNamespace(id=i, message=f"CeraVe {i}", date=datetime(2026, 12, day, tzinfo=timezone.utc))

    class FakeClient:
        async def iter_messages(self, entity, search, limit):
            for item in entity.messages:
                yield item

    async def run() -> None:
        service = ChannelService(FakeClient(), [])
        service.joined = [
            SimpleNamespace(id=1, title="Ochiq", username="shop", messages=[msg(5, 1)]),
            SimpleNamespace(id=2, title="Yopiq", username=None, messages=[msg(7, 9)]),
        ]
        posts = await service.search("CeraVe")
        assert [p.url for p in posts] == ["https://t.me/c/2/7", "https://t.me/shop/5"]

    asyncio.run(run())


def test_format_results_escapes_and_reports_missing() -> None:
    text = format_results("<b>", {"Uzum Market": [Offer("A & B", "https://uzum.uz/1")], "OLX": None}, None)
    assert "&lt;b&gt;" in text and "A &amp; B" in text
    assert "hozir tekshirib bo‘lmadi" in text
    assert "Kanal qidiruvi hali sozlanmagan." in text
