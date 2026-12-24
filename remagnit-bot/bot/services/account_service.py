"""Bot egasining Telegram akkauntini ulash, saqlash va uzish."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from telethon import TelegramClient, errors
from telethon.sessions import StringSession

from .channel_service import ChannelService, parse_channels

logger = logging.getLogger(__name__)


class AccountManager:
    """
    Userbot sozlamalarini faylda saqlaydi (botda kiritilgani muhit o'zgaruvchilaridan ustun)
    va ulangan akkaunt uchun ChannelService'ni boshqaradi.
    """

    def __init__(self, path: str | Path, client_factory: Any = TelegramClient) -> None:
        self.path = Path(path)
        self.client_factory = client_factory
        self.service: ChannelService | None = None
        self._pending: dict[str, Any] | None = None
        self._lock = asyncio.Lock()
        self.data: dict[str, str] = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text())
            except (OSError, ValueError):
                logger.error("Akkaunt sozlamalari faylini o'qib bo'lmadi.")

    def get(self, name: str) -> str:
        if name in self.data:
            return self.data[name]
        return os.getenv(f"TELEGRAM_{name.upper()}", "").strip()

    def _save(self, **values: str) -> None:
        self.data.update(values)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as file:
            json.dump(self.data, file)
        tmp.replace(self.path)

    def _activate(self, client: Any) -> None:
        self.service = ChannelService(client, parse_channels(self.get("channels")))
        self.service.start_joining()

    async def start(self) -> None:
        """Saqlangan sessiya bo'lsa, unga qayta ulanadi."""
        session, api_id, api_hash = self.get("session"), self.get("api_id"), self.get("api_hash")
        if not (session and api_id and api_hash):
            logger.info("Telegram akkaunt ulanmagan. Botda /connect yuboring.")
            return
        try:
            client = self.client_factory(StringSession(session), int(api_id), api_hash)
            await client.connect()
            if not await client.is_user_authorized():
                await client.disconnect()
                logger.error("Telegram sessiyasi bekor qilingan. /connect bilan qayta ulang.")
                return
        except Exception as exc:
            logger.error("Akkauntni ulab bo'lmadi: %s", type(exc).__name__)
            return
        self._activate(client)

    async def send_code(self, api_id: int, api_hash: str, phone: str) -> int:
        """Kirish kodini so'raydi va kod uzunligini qaytaradi."""
        async with self._lock:
            await self._drop_pending()
            client = self.client_factory(StringSession(), api_id, api_hash)
            try:
                await client.connect()
                sent = await client.send_code_request(phone)
            except BaseException:
                await client.disconnect()
                raise
            self._pending = {
                "client": client,
                "api_id": str(api_id),
                "api_hash": api_hash,
                "phone": phone,
                "hash": sent.phone_code_hash,
            }
            return int(getattr(sent.type, "length", 5) or 5)

    async def sign_in(self, code: str) -> bool:
        """True — ulandi; False — ikki bosqichli parol kerak."""
        async with self._lock:
            pending = self._require_pending()
            try:
                await pending["client"].sign_in(
                    phone=pending["phone"], code=code, phone_code_hash=pending["hash"]
                )
            except errors.SessionPasswordNeededError:
                return False
            await self._finish()
            return True

    async def sign_in_password(self, password: str) -> None:
        async with self._lock:
            await self._require_pending()["client"].sign_in(password=password)
            await self._finish()

    def _require_pending(self) -> dict[str, Any]:
        if not self._pending:
            raise RuntimeError("Ulash jarayoni boshlanmagan.")
        return self._pending

    async def _finish(self) -> None:
        pending = self._require_pending()
        client = pending["client"]
        if self.service:
            await self.service.close()
        self._save(api_id=pending["api_id"], api_hash=pending["api_hash"], session=client.session.save())
        self._pending = None
        self._activate(client)

    async def _drop_pending(self) -> None:
        if self._pending:
            await self._pending["client"].disconnect()
            self._pending = None

    async def cancel(self) -> None:
        async with self._lock:
            await self._drop_pending()

    async def disconnect_account(self) -> bool:
        """Akkauntdan chiqadi (Telegram'dagi sessiya ham o'chadi)."""
        async with self._lock:
            if not self.service:
                return False
            service, self.service = self.service, None
            service.stop_joining()
            try:
                await service.client.log_out()
            finally:
                self._save(session="")
            return True

    @property
    def serper_key(self) -> str:
        return self.data.get("serper_key") or os.getenv("SERPER_API_KEY", "").strip()

    def set_serper_key(self, key: str) -> None:
        self._save(serper_key=key)

    def channels(self) -> list[str]:
        return [
            f"@{value}" if kind == "public" else f"t.me/+{value}"
            for kind, value in parse_channels(self.get("channels"))
        ]

    def add_channels(self, raw: str) -> int:
        """Ro'yxatga qo'shadi va jami kanallar sonini qaytaradi."""
        self._set_channels(" ".join([*self.channels(), raw]))
        return len(self.channels())

    def remove_channels(self, raw: str) -> int:
        """Ro'yxatdan olib tashlaydi va nechtasi o'chirilganini qaytaradi."""
        removed = {(kind, value.lower()) for kind, value in parse_channels(raw)}
        before = parse_channels(self.get("channels"))
        kept = [
            f"@{value}" if kind == "public" else f"t.me/+{value}"
            for kind, value in before
            if (kind, value.lower()) not in removed
        ]
        self._set_channels(" ".join(kept))
        return len(before) - len(kept)

    def _set_channels(self, raw: str) -> None:
        self._save(channels=raw)
        if self.service:
            self.service.stop_joining()
            self.service = ChannelService(self.service.client, parse_channels(raw))
            self.service.start_joining()

    async def close(self) -> None:
        await self.cancel()
        if self.service:
            await self.service.close()
