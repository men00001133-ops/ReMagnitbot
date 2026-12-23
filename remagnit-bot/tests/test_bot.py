"""ReMagnit boti uchun asosiy unit testlar."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Message

from bot.database import Database
from bot.handlers.start import send_long_html
from bot.main import RateLimitMiddleware
from bot.services.product_service import ProductService


def test_clean_ddg_url_unwraps_redirect() -> None:
    """DuckDuckGo redirect havolasidan asl URL ajratib olinishi kerak."""
    raw = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fuzum.uz%2Fproduct%2Fcerave-123&rut=abc"
    assert ProductService._clean_ddg_url(raw) == "https://uzum.uz/product/cerave-123"


def test_clean_ddg_url_keeps_direct_url() -> None:
    """Oddiy URL o'zgarishsiz qaytishi kerak."""
    direct = "https://t.me/beauty_uz_shop/45"
    assert ProductService._clean_ddg_url(direct) == direct


def test_database_upsert_and_history(tmp_path: Path) -> None:
    """SQLite bazasi foydalanuvchi va so'rovlar tarixini to'g'ri saqlashi kerak."""
    async def run() -> None:
        db = Database(tmp_path / "test.db")
        await db.init()
        await db.upsert_user(101, "nilufar", "Nilufar Karimova")
        await db.log_request(101, "product_text", "CeraVe Cream", "Tarkibi yaxshi")
        history = await db.get_user_history(101, limit=5)
        assert len(history) == 1
        assert history[0]["request_type"] == "product_text"
        assert history[0]["query_text"] == "CeraVe Cream"

    asyncio.run(run())


def test_send_long_html_splits_messages() -> None:
    """3900 belgidan uzun xabarlar bo'laklarga ajratib yuborilishi kerak."""
    async def run() -> None:
        mock_msg = SimpleNamespace(answer=AsyncMock())
        long_text = ("A" * 2000) + "\n\n" + ("B" * 2500)
        await send_long_html(mock_msg, long_text, max_len=3900)  # type: ignore[arg-type]
        assert mock_msg.answer.await_count == 2

    asyncio.run(run())


def test_rate_limit_middleware_blocks_rapid_requests() -> None:
    """RateLimitMiddleware ketma-ket tezkor so'rovlarni vaqtincha to'xtatishi kerak."""
    async def run() -> None:
        middleware = RateLimitMiddleware(cooldown_seconds=5.0, max_per_minute=10)
        handler = AsyncMock(return_value="OK")

        msg1 = AsyncMock(spec=Message)
        msg1.from_user = SimpleNamespace(id=777)
        msg1.text = "CeraVe"
        msg1.answer = AsyncMock()

        msg2 = AsyncMock(spec=Message)
        msg2.from_user = SimpleNamespace(id=777)
        msg2.text = "La Roche-Posay"
        msg2.answer = AsyncMock()

        res1 = await middleware(handler, msg1, {})
        res2 = await middleware(handler, msg2, {})

        assert res1 == "OK"
        assert res2 is None
        msg2.answer.assert_awaited_once()

    asyncio.run(run())
