"""Userbot: Telegram kanallariga akkaunt egasi nomidan qo'shilish va ulardan qidirish.

Bot API kanallar ichidan qidira olmaydi, shuning uchun Telethon (MTProto) ishlatiladi.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from telethon import TelegramClient, errors
from telethon.sessions import StringSession
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import CheckChatInviteRequest, ImportChatInviteRequest

logger = logging.getLogger(__name__)

JOIN_DELAY_SECONDS = 15.0
MAX_FLOOD_WAIT_SECONDS = 600


@dataclass
class ChannelPost:
    channel: str
    text: str
    url: str
    date: datetime


def parse_channels(raw: str) -> list[tuple[str, str]]:
    """
    Vergul/bo'sh joy bilan ajratilgan ro'yxatni o'qiydi.
    Natija: ("public", username) yoki ("invite", hash).
    """
    channels: list[tuple[str, str]] = []
    for item in re.split(r"[\s,;]+", raw or ""):
        item = re.sub(r"^(https?://)?(t\.me|telegram\.me)/", "", item.strip()).strip("/")
        if not item:
            continue
        if item.startswith("+"):
            entry = ("invite", item[1:])
        elif item.startswith("joinchat/"):
            entry = ("invite", item.split("/", 1)[1])
        else:
            entry = ("public", item.lstrip("@").split("/")[0])
        if entry[1] and entry not in channels:
            channels.append(entry)
    return channels


class ChannelService:
    """Berilgan kanallarga qo'shiladi va ular ichidan mahsulot qidiradi."""

    def __init__(self, client: Any, channels: list[tuple[str, str]]) -> None:
        self.client = client
        self.channels = channels
        self.joined: list[Any] = []
        self._lock = asyncio.Lock()
        self._join_task: asyncio.Task[None] | None = None

    @classmethod
    async def from_env(cls) -> "ChannelService | None":
        """Sozlamalar to'liq bo'lsa userbotni ulaydi, aks holda None qaytaradi."""
        names = ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION", "TELEGRAM_CHANNELS")
        values = {name: os.getenv(name, "").strip() for name in names}
        missing = [name for name, value in values.items() if not value]
        if missing:
            logger.warning("Kanal qidiruvi o'chiq, yetishmayapti: %s", ", ".join(missing))
            return None
        try:
            client = TelegramClient(
                StringSession(values["TELEGRAM_SESSION"]),
                int(values["TELEGRAM_API_ID"]),
                values["TELEGRAM_API_HASH"],
            )
            await client.connect()
            if not await client.is_user_authorized():
                await client.disconnect()
                logger.error("TELEGRAM_SESSION yaroqsiz yoki bekor qilingan.")
                return None
        except Exception as exc:
            logger.error("Userbotni ulab bo'lmadi: %s", type(exc).__name__)
            return None
        service = cls(client, parse_channels(values["TELEGRAM_CHANNELS"]))
        service._join_task = asyncio.create_task(service.join_all())
        return service

    async def _join(self, kind: str, value: str) -> tuple[Any, bool]:
        """(kanal, yangi qo'shildimi) qaytaradi."""
        if kind == "public":
            entity = await self.client.get_entity(value)
            if getattr(entity, "left", False):
                await self.client(JoinChannelRequest(entity))
                return entity, True
            return entity, False
        invite = await self.client(CheckChatInviteRequest(value))
        if getattr(invite, "chat", None) is not None and not getattr(invite.chat, "left", False):
            return invite.chat, False
        updates = await self.client(ImportChatInviteRequest(value))
        return updates.chats[0], True

    async def join_all(self) -> None:
        """Kanallarga birma-bir, Telegram cheklovlariga rioya qilib qo'shiladi."""
        for kind, value in self.channels:
            for _attempt in range(2):
                try:
                    entity, is_new = await self._join(kind, value)
                    self.joined.append(entity)
                    if is_new:
                        await asyncio.sleep(JOIN_DELAY_SECONDS)
                except errors.FloodWaitError as exc:
                    if exc.seconds > MAX_FLOOD_WAIT_SECONDS:
                        logger.error("Telegram %s soniya kutishni talab qildi, qo'shilish to'xtatildi.", exc.seconds)
                        return
                    await asyncio.sleep(exc.seconds + 1)
                    continue
                except Exception as exc:
                    logger.warning("Kanalga qo'shilib bo'lmadi (%s): %s", value, type(exc).__name__)
                break
        logger.info("Kanallar tayyor: %s/%s", len(self.joined), len(self.channels))

    async def search(self, query: str, per_channel: int = 3, limit: int = 10) -> list[ChannelPost]:
        """Qo'shilgan kanallardagi eng yangi mos postlarni qaytaradi."""
        posts: list[ChannelPost] = []
        async with self._lock:
            for entity in list(self.joined):
                title = getattr(entity, "title", "") or "Kanal"
                username = getattr(entity, "username", None)
                try:
                    async for msg in self.client.iter_messages(entity, search=query, limit=per_channel):
                        if not msg.message:
                            continue
                        url = (
                            f"https://t.me/{username}/{msg.id}"
                            if username
                            else f"https://t.me/c/{entity.id}/{msg.id}"
                        )
                        posts.append(ChannelPost(title, msg.message, url, msg.date))
                except errors.FloodWaitError as exc:
                    logger.warning("Qidiruvda Telegram cheklovi: %s soniya", exc.seconds)
                    break
                except Exception as exc:
                    logger.warning("%s kanalida qidirib bo'lmadi: %s", title, type(exc).__name__)
        posts.sort(key=lambda post: post.date, reverse=True)
        return posts[:limit]

    async def close(self) -> None:
        if self._join_task:
            self._join_task.cancel()
        await self.client.disconnect()
