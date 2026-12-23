"""SQLite ma'lumotlar bazasi bilan ishlash moduli."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import aiosqlite

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path("data/remagnit.db")


class Database:
    """Foydalanuvchilar va so'rovlar tarixini SQLite'da saqlovchi asinxron sinf."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        """Ma'lumotlar bazasi jadvallarini yaratadi."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS request_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    request_type TEXT NOT NULL,
                    query_text TEXT,
                    response_summary TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
                """
            )
            await db.commit()
        logger.info("SQLite ma'lumotlar bazasi tayyor: %s", self.db_path)

    async def upsert_user(
        self,
        user_id: int,
        username: str | None,
        full_name: str,
    ) -> None:
        """Foydalanuvchini bazaga qo'shadi yoki ma'lumotlarini yangilaydi."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, username, full_name)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name
                """,
                (user_id, username, full_name),
            )
            await db.commit()

    async def log_request(
        self,
        user_id: int,
        request_type: str,
        query_text: str,
        response_summary: str,
    ) -> None:
        """Foydalanuvchi so'rovini tarix jadvaliga yozadi."""
        truncated_summary = response_summary[:500]
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO request_history (user_id, request_type, query_text, response_summary)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, request_type, query_text[:300], truncated_summary),
            )
            await db.commit()

    async def get_user_history(self, user_id: int, limit: int = 5) -> list[dict[str, Any]]:
        """Foydalanuvchining oxirgi so'rovlarini qaytaradi."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT request_type, query_text, created_at
                FROM request_history
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, limit),
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
