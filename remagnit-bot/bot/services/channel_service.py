"""Userbot: Telegram kanallariga akkaunt egasi nomidan qo'shilish va ulardan qidirish.

Bot API kanallar ichidan qidira olmaydi, shuning uchun Telethon (MTProto) ishlatiladi.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from telethon import errors
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import CheckChatInviteRequest, ImportChatInviteRequest

from .text_utils import query_terms, required_matches, similar_words, tokenize

logger = logging.getLogger(__name__)

JOIN_DELAY_SECONDS = 15.0
MAX_FLOOD_WAIT_SECONDS = 600
INDEX_LIMIT = 1500  # har bir kanaldan xotirada saqlanadigan oxirgi postlar
REFRESH_SECONDS = 60  # yangi postlarni tekshirish oralig'i
RELOAD_SECONDS = 3600  # tahrirlangan/o'chirilgan postlar uchun to'liq qayta o'qish
SEARCH_WAIT_SECONDS = 6.0


@dataclass
class ChannelPost:
    channel: str
    text: str
    url: str
    date: datetime
    score: float = 1.0


@dataclass
class _Entry:
    text: str
    date: datetime
    words: frozenset[str]


@dataclass
class _ChannelIndex:
    entries: dict[int, _Entry]
    refreshed: float
    loaded: float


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
        # Telegram username'larida katta-kichik harf farqlanmaydi
        known = [(k, v.lower() if k == "public" else v) for k, v in channels]
        key = (entry[0], entry[1].lower() if entry[0] == "public" else entry[1])
        if entry[1] and key not in known:
            channels.append(entry)
    return channels


class ChannelService:
    """Berilgan kanallarga qo'shiladi va ular ichidan mahsulot qidiradi."""

    def __init__(self, client: Any, channels: list[tuple[str, str]]) -> None:
        self.client = client
        self.channels = channels
        self.joined: list[Any] = []
        self._index: dict[int, _ChannelIndex] = {}
        self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._join_task: asyncio.Task[None] | None = None

    def start_joining(self) -> None:
        self._join_task = asyncio.create_task(self.join_all())

    def stop_joining(self) -> None:
        if self._join_task:
            self._join_task.cancel()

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
                    await self._try_refresh(entity)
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

    async def _refresh(self, entity: Any) -> None:
        """Kanalning oxirgi postlarini xotiraga o'qiydi (keyingi safar faqat yangilarini)."""
        async with self._locks[entity.id]:
            now = time.monotonic()
            index = self._index.get(entity.id)
            if index and now - index.refreshed < REFRESH_SECONDS:
                return
            if index and now - index.loaded >= RELOAD_SECONDS:
                index_entries, min_id, loaded = {}, 0, now
            elif index:
                index_entries, loaded = dict(index.entries), index.loaded
                min_id = max(index_entries, default=0)
            else:
                index_entries, min_id, loaded = {}, 0, now
            async for msg in self.client.iter_messages(entity, limit=INDEX_LIMIT, min_id=min_id):
                if msg.message:
                    index_entries[msg.id] = _Entry(msg.message, msg.date, frozenset(tokenize(msg.message)))
            newest = sorted(index_entries, reverse=True)[:INDEX_LIMIT]
            self._index[entity.id] = _ChannelIndex({i: index_entries[i] for i in newest}, now, loaded)

    async def _try_refresh(self, entity: Any) -> None:
        try:
            await self._refresh(entity)
        except Exception as exc:
            logger.warning("Kanalni o'qib bo'lmadi (%s): %s", getattr(entity, "title", ""), type(exc).__name__)

    @staticmethod
    def _post(entity: Any, msg_id: int, text: str, date: datetime, score: float) -> ChannelPost:
        username = getattr(entity, "username", None)
        url = f"https://t.me/{username}/{msg_id}" if username else f"https://t.me/c/{entity.id}/{msg_id}"
        return ChannelPost(getattr(entity, "title", "") or "Kanal", text, url, date, score)

    def _search_index(self, entity: Any, terms: list[str]) -> list[ChannelPost]:
        index = self._index.get(entity.id)
        if not index or not terms:
            return []
        vocabulary: set[str] = set().union(*(e.words for e in index.entries.values()))
        matches = [similar_words(term, vocabulary) for term in terms]
        posts = []
        for msg_id, entry in index.entries.items():
            hits = sum(1 for words in matches if not words.isdisjoint(entry.words))
            if hits >= required_matches(len(terms)):
                posts.append(self._post(entity, msg_id, entry.text, entry.date, hits / len(terms)))
        return posts

    async def _search_server(self, entity: Any, query: str, limit: int) -> list[ChannelPost]:
        """Telegram'ning o'z qidiruvi: xotiradagidan eskiroq postlarni ham topadi."""
        posts: list[ChannelPost] = []
        try:
            async for msg in self.client.iter_messages(entity, search=query, limit=limit):
                if msg.message:
                    posts.append(self._post(entity, msg.id, msg.message, msg.date, 1.0))
        except errors.FloodWaitError as exc:
            logger.warning("Qidiruvda Telegram cheklovi: %s soniya", exc.seconds)
        except Exception as exc:
            logger.warning("%s kanalida qidirib bo'lmadi: %s", getattr(entity, "title", ""), type(exc).__name__)
        return posts

    async def _search_channel(self, entity: Any, query: str, terms: list[str], limit: int) -> list[ChannelPost]:
        refresh = asyncio.create_task(self._try_refresh(entity))
        # Vaqt tugasa o'qish fonda davom etadi
        await asyncio.wait([refresh], timeout=SEARCH_WAIT_SECONDS)
        posts = self._search_index(entity, terms)
        if len(posts) < limit:
            try:
                posts += await asyncio.wait_for(self._search_server(entity, query, limit), SEARCH_WAIT_SECONDS)
            except asyncio.TimeoutError:
                logger.warning("%s kanalida qidiruv vaqti tugadi", getattr(entity, "title", ""))
        unique = {post.url: post for post in posts}
        return sorted(unique.values(), key=lambda p: (p.score, p.date), reverse=True)[:limit]

    async def search(self, query: str, per_channel: int = 3, limit: int = 10) -> list[ChannelPost]:
        """Barcha qo'shilgan kanallardan parallel qidiradi: eng mos va eng yangi postlar oldin."""
        terms = query_terms(query)
        results = await asyncio.gather(
            *(self._search_channel(entity, query, terms, per_channel) for entity in list(self.joined))
        )
        posts = sorted((p for found in results for p in found), key=lambda p: (p.score, p.date), reverse=True)
        unique: dict[str, ChannelPost] = {}
        for post in posts:  # bir xil e'lon bir nechta kanalda bo'lsa, bittasi qoladi
            unique.setdefault(" ".join(post.text.split()), post)
        return list(unique.values())[:limit]

    async def close(self) -> None:
        self.stop_joining()
        await self.client.disconnect()
