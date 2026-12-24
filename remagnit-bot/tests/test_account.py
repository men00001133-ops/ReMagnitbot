"""Akkaunt ulash oqimi: haqiqiy dispatcher, soxta Telegram."""

from __future__ import annotations

import asyncio
import datetime
from pathlib import Path
from types import SimpleNamespace

from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, Update
from telethon import errors

from bot.handlers.account import router
from bot.services.account_service import AccountManager
from bot.services.market_service import MarketService


class FakeClient:
    def __init__(self, *_args) -> None:
        self.session = SimpleNamespace(save=lambda: "SESSION")

    async def connect(self): ...
    async def disconnect(self): ...
    async def log_out(self): ...

    async def is_user_authorized(self):
        return True

    async def send_code_request(self, phone):
        return SimpleNamespace(phone_code_hash="h", type=SimpleNamespace(length=5))

    async def sign_in(self, phone=None, code=None, phone_code_hash=None, password=None):
        if password is None:
            assert code == "12345"
            raise errors.SessionPasswordNeededError(request=None)
        assert password == "secret"


def test_connect_flow_is_owner_only_and_persists(tmp_path: Path, monkeypatch) -> None:
    for name in ("API_ID", "API_HASH", "SESSION", "CHANNELS"):
        monkeypatch.delenv(f"TELEGRAM_{name}", raising=False)
    sent: list[str] = []

    async def fake_call(self, method, request_timeout=None):
        sent.append(getattr(method, "text", None) or type(method).__name__)
        if type(method).__name__ == "SendMessage":
            chat = Chat(id=1, type="private")
            return Message(message_id=len(sent), date=datetime.datetime.now(), chat=chat, text="x").as_(self)
        return True

    monkeypatch.setattr(Bot, "__call__", fake_call)
    path = tmp_path / "userbot.json"

    async def run() -> None:
        account = AccountManager(path, client_factory=FakeClient)
        bot, dp = Bot("1:a"), Dispatcher()
        dp["account"], dp["admin_id"] = account, 1
        market, product = MarketService(""), SimpleNamespace(serper_api_key="")

        async def check_key(key: str) -> bool:
            return key == "good-key"

        market.check_key = check_key
        dp["market_service"], dp["product_service"] = market, product
        router._parent_router = None
        dp.include_router(router)

        def message(text: str, user: int = 1) -> Update:
            body = {"message_id": 1, "date": 0, "chat": {"id": user, "type": "private"},
                    "from": {"id": user, "is_bot": False, "first_name": "a"}, "text": text}
            if text.startswith("/"):
                body["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
            return Update.model_validate({"update_id": 1, "message": body})

        def press(key: str) -> Update:
            user = {"id": 1, "is_bot": False, "first_name": "a"}
            origin = {"message_id": 9, "date": 1, "chat": {"id": 1, "type": "private"}, "text": "k"}
            return Update.model_validate({"update_id": 2, "callback_query": {
                "id": "1", "from": user, "chat_instance": "x", "data": f"code:{key}", "message": origin}})

        await dp.feed_update(bot, message("/connect", user=2))
        assert "faqat bot egasi" in sent[-1]
        for text in ("/connect", "123", "a" * 32, "+998 90 123-45-67"):
            await dp.feed_update(bot, message(text))
        for digit in "12345":
            await dp.feed_update(bot, press(digit))
        await dp.feed_update(bot, message("secret"))
        assert account.service is not None

        await dp.feed_update(bot, message("@shop_uz"))
        await dp.feed_update(bot, message("@Beauty @SHOP_UZ"))
        await dp.feed_update(bot, message("@oldshop"))
        await dp.feed_update(bot, message("/remove @oldshop"))
        assert account.channels() == ["@shop_uz", "@Beauty"]
        before = len(sent)
        await dp.feed_update(bot, message("@evil_channel", user=2))
        await dp.feed_update(bot, message("CeraVe @shop_uz"))
        assert len(sent) == before

        await dp.feed_update(bot, message("/serper"))
        await dp.feed_update(bot, message("bad"))
        assert market.api_key == ""
        await dp.feed_update(bot, message("good-key"))
        assert market.api_key == product.serper_api_key == "good-key"
        await account.close()

        restored = AccountManager(path, client_factory=FakeClient)
        assert restored.get("session") == "SESSION"
        assert restored.serper_key == "good-key"
        assert restored.get("channels") == "@shop_uz @Beauty"
        assert path.stat().st_mode & 0o077 == 0
        assert await restored.disconnect_account() is False

    asyncio.run(run())
