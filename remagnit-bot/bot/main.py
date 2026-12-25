"""ReMagnit Telegram botining asosiy ishga tushirish nuqtasi."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, Message, TelegramObject
from dotenv import load_dotenv

from bot.database import Database
from bot.handlers import get_main_router
from bot.services.ai_service import AIService
from bot.services.account_service import AccountManager
from bot.services.market_service import MarketService
from bot.services.product_service import ProductService
from bot.services.search_service import UnifiedSearch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseMiddleware):
    """Foydalanuvchilar tomonidan juda ko'p so'rov yuborilishini cheklovchi himoya."""

    def __init__(
        self, cooldown_seconds: float = 4.0, max_per_minute: int = 10, exempt_id: int | None = None
    ) -> None:
        self.exempt_id = exempt_id
        self.cooldown_seconds = cooldown_seconds
        self.max_per_minute = max_per_minute
        self._last_request: dict[int, float] = {}
        self._minute_window: dict[int, list[float]] = defaultdict(list)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # Bot egasi cheklanmaydi (/connect bosqichlari ketma-ket yoziladi)
        if not isinstance(event, Message) or not event.from_user or event.from_user.id == self.exempt_id:
            return await handler(event, data)

        # Buyruqlar (/start, /help, /history) uchun qat'iy cheklov qo'ymaymiz
        # ("/search nom" qidiruvni darhol boshlaydi, shuning uchun u cheklanadi)
        if event.text and event.text.startswith("/") and not event.text.startswith("/search "):
            return await handler(event, data)

        user_id = event.from_user.id
        now = time.monotonic()

        last_ts = self._last_request.get(user_id, 0.0)
        if now - last_ts < self.cooldown_seconds:
            wait_sec = max(1, int(self.cooldown_seconds - (now - last_ts)) + 1)
            await event.answer(
                f"⏳ Iltimos, biroz shoshilmang. Keyingi so‘rovni {wait_sec} soniyadan keyin yuboring."
            )
            return None

        recent = [ts for ts in self._minute_window[user_id] if now - ts < 60.0]
        if len(recent) >= self.max_per_minute:
            self._minute_window[user_id] = recent
            await event.answer(
                "🌸 Bir daqiqada juda ko‘p so‘rov yubordingiz. "
                "Iltimos, 1 daqiqa dam olib, qayta urinib ko‘ring."
            )
            return None

        recent.append(now)
        self._minute_window[user_id] = recent
        self._last_request[user_id] = now

        return await handler(event, data)


async def set_bot_commands(bot: Bot) -> None:
    """Telegram menyusidagi '/' buyruqlar ro'yxatini (padskazka) sozlaydi."""
    commands = [
        BotCommand(command="start", description="🌸 Botni ishga tushirish va menyu"),
        BotCommand(command="search", description="🔎 Marketlar va kanallardan qidirish"),
        BotCommand(command="product", description="🧴 Mahsulotni tahlil qilish"),
        BotCommand(command="face", description="✨ Yuz va terini tahlil qilish"),
        BotCommand(command="compare", description="⚖️ Ikki mahsulotni solishtirish"),
        BotCommand(command="routine", description="🗓 Kunlik parvarish rejasi"),
        BotCommand(command="history", description="📜 Oxirgi so‘rovlar tarixi"),
        BotCommand(command="connect", description="🔗 Akkauntni ulash (bot egasi)"),
        BotCommand(command="channels", description="📢 Kanallar ro‘yxati (bot egasi)"),
        BotCommand(command="serper", description="🔑 Market qidiruvi kaliti (bot egasi)"),
        BotCommand(command="help", description="ℹ️ Foydalanish qo‘llanmasi"),
    ]
    await bot.set_my_commands(commands)


async def main() -> None:
    """Botni sozlash va polling rejimida ishga tushirish."""
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN")
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    db_path = os.getenv("DB_PATH", "data/remagnit.db")
    cooldown = float(os.getenv("RATE_LIMIT_SECONDS", "4"))

    if not bot_token:
        raise RuntimeError("BOT_TOKEN muhit o'zgaruvchisi .env faylida ko'rsatilmagan.")
    if not gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY muhit o'zgaruvchisi .env faylida ko'rsatilmagan.")

    db = Database(db_path=db_path)
    await db.init()

    ai_service = AIService(api_key=gemini_api_key)

    admin_raw = os.getenv("ADMIN_ID", "").strip()
    admin_id = int(admin_raw) if admin_raw.isdigit() else None
    # Sessiya bazaning yonida turadi: deploylarda saqlanishi uchun shu papkaga volume kerak
    account = AccountManager(Path(db_path).parent / "userbot.json")
    await account.start()
    market_service = MarketService(account.serper_key)
    product_service = ProductService(ai_service, UnifiedSearch(market_service, account))

    bot = Bot(
        token=bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    dp = Dispatcher()
    dp["db"] = db
    dp["ai_service"] = ai_service
    dp["product_service"] = product_service
    dp["market_service"] = market_service
    dp["account"] = account
    dp["admin_id"] = admin_id

    dp.message.middleware(RateLimitMiddleware(cooldown_seconds=cooldown, max_per_minute=10, exempt_id=admin_id))
    dp.include_router(get_main_router())

    await set_bot_commands(bot)
    logger.info("ReMagnit boti ishga tushdi!")

    try:
        await dp.start_polling(bot)
    finally:
        await account.close()
        await ai_service.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
