"""Market va kanal qidiruvi testlari (tarmoqsiz)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from bot.services.ai_service import AIService
from bot.services.channel_service import ChannelService, parse_channels
from bot.services.market_service import Offer, _on_domain, extract_price
from bot.services.search_service import SearchResults, format_results
from bot.services.text_utils import sanitize_html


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
        async def iter_messages(self, entity, limit, search=None, min_id=0):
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
    text = format_results("<b>", SearchResults({"Uzum Market": [Offer("A & B", "https://uzum.uz/1")], "OLX": None}))
    assert "&lt;b&gt;" in text and "A &amp; B" in text
    assert "hozir tekshirib bo‘lmadi" in text
    assert "Kanal qidiruvi hali sozlanmagan." in text


def test_channel_search_matches_cyrillic_and_typos() -> None:
    texts = ["Цераве увлажняющий крем — 189 минг", "Cetaphil lotion", "CeraVe penka", "Ниацинамид сыворотка"]
    items = [
        SimpleNamespace(id=i, message=t, date=datetime(2026, 12, 1, tzinfo=timezone.utc))
        for i, t in enumerate(texts, 1)
    ]

    class FakeClient:
        async def iter_messages(self, entity, limit, search=None, min_id=0):
            if search:  # Telegram'ning o'z qidiruvi kirillcha postni topmaydi
                return
            for item in items:
                if item.id > min_id:
                    yield item

    async def run() -> None:
        service = ChannelService(FakeClient(), [])
        service.joined = [SimpleNamespace(id=1, title="Shop", username="shop")]
        for query, expected in (
            ("CeraVe krem narxi", ["1"]),
            ("niacinamide serum", ["4"]),
            ("cetafil", ["2"]),
            ("bioderma", []),
        ):
            posts = await service.search(query)
            assert [p.url.rsplit("/", 1)[1] for p in posts] == expected, query
        assert extract_price(texts[0]) == "189 минг"

    asyncio.run(run())


def test_sanitize_html_keeps_only_balanced_telegram_tags() -> None:
    assert sanitize_html("**Krem** <ul> 5 < 6 & <b>qalin") == "<b>Krem</b> &lt;ul&gt; 5 &lt; 6 &amp; <b>qalin</b>"
    assert sanitize_html("x</i> <i>y</i>") == "x <i>y</i>"


def test_ai_falls_back_and_lists_sources() -> None:
    calls = []

    async def fake_request(model, body, timeout):
        calls.append((model, "tools" in body))
        if len(calls) == 1:
            raise RuntimeError("HTTP 429")
        return {"candidates": [{"content": {"parts": [{"text": "Javob"}]}}]}

    async def run() -> None:
        ai = AIService(api_key="x", model="smart")
        ai._request = fake_request
        text = await ai.analyze_product("CeraVe")
        assert calls == [("smart", True), ("smart", False)]
        assert "Internetdan tekshirilmadi" in text

    asyncio.run(run())


def test_followup_question_reuses_product_and_skips_price_list() -> None:
    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.base import StorageKey
    from aiogram.fsm.storage.memory import MemoryStorage

    from bot.handlers.product import handle_product_text

    sent: list[str] = []
    searched: list[str] = []
    analyzed: list[tuple] = []

    async def answer(text, **kwargs):
        sent.append(text)

        async def delete() -> None:
            pass

        return SimpleNamespace(delete=delete, edit_text=answer)

    async def identify(text, previous):
        return ("CeraVe krem", bool(previous))

    async def search(name):
        searched.append(name)
        return SearchResults()

    async def analyze(name, image_bytes, question, followup):
        analyzed.append((name, question, followup))
        return "Tahlil"

    async def chat_action(*args):
        pass

    service = SimpleNamespace(identify=identify, search=search, analyze=analyze)

    async def run() -> None:
        state = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=1, user_id=1))
        for text in ("cerave krem", "homiladorlikda bo‘ladimi?"):
            message = SimpleNamespace(
                text=text, from_user=None, answer=answer, chat=SimpleNamespace(id=1),
                bot=SimpleNamespace(send_chat_action=chat_action),
            )
            await handle_product_text(message, service, None, state)

    asyncio.run(run())
    assert searched == ["CeraVe krem"]
    assert analyzed[1] == ("CeraVe krem", "homiladorlikda bo‘ladimi?", True)
    assert sent.count("Tahlil") == 2
