import secrets
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import aiosqlite

from .config import Config

logger = logging.getLogger(__name__)

DB_PATH = str(Config.DB_FILE)


                                                                 

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    instagram_user_id TEXT    UNIQUE NOT NULL,
    instagram_username TEXT,
    telegram_user_id  INTEGER UNIQUE,
    connected_at      TEXT,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS connect_tokens (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    instagram_user_id TEXT    NOT NULL,
    token             TEXT    UNIQUE NOT NULL,
    expires_at        TEXT    NOT NULL,
    used              INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS processed_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  TEXT UNIQUE NOT NULL,
    processed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_tokens_token ON connect_tokens(token);
CREATE INDEX IF NOT EXISTS idx_users_ig      ON users(instagram_user_id);
CREATE INDEX IF NOT EXISTS idx_users_tg      ON users(telegram_user_id);
"""


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()
    logger.info("دیتابیس آماده شد: %s", DB_PATH)


                                                                 

async def get_user_by_instagram(instagram_user_id: str) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE instagram_user_id = ?", (instagram_user_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_user_by_telegram(telegram_user_id: int) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE telegram_user_id = ?", (telegram_user_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def upsert_instagram_user(instagram_user_id: str, username: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (instagram_user_id, instagram_username)
            VALUES (?, ?)
            ON CONFLICT(instagram_user_id) DO UPDATE SET instagram_username=excluded.instagram_username
            """,
            (instagram_user_id, username),
        )
        await db.commit()


async def link_telegram(instagram_user_id: str, telegram_user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET telegram_user_id = ?, connected_at = datetime('now')
            WHERE instagram_user_id = ?
            """,
            (telegram_user_id, instagram_user_id),
        )
        await db.commit()


async def unlink_telegram(telegram_user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET telegram_user_id = NULL, connected_at = NULL WHERE telegram_user_id = ?",
            (telegram_user_id,),
        )
        await db.commit()


async def get_all_users(limit: int = 50) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (limit,)
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


async def count_users() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE telegram_user_id IS NOT NULL"
        ) as cur:
            connected = (await cur.fetchone())[0]
    return {"total": total, "connected": connected}


                                                                 

TOKEN_TTL_MINUTES = 30


async def create_connect_token(instagram_user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=TOKEN_TTL_MINUTES)
    ).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
                                                           
        await db.execute(
            "DELETE FROM connect_tokens WHERE instagram_user_id = ? AND (used = 1 OR expires_at < datetime('now'))",
            (instagram_user_id,),
        )
        await db.execute(
            "INSERT INTO connect_tokens (instagram_user_id, token, expires_at) VALUES (?, ?, ?)",
            (instagram_user_id, token, expires_at),
        )
        await db.commit()
    return token


async def consume_connect_token(token: str) -> Optional[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT * FROM connect_tokens
            WHERE token = ? AND used = 0 AND expires_at > datetime('now')
            """,
            (token,),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return None
        await db.execute(
            "UPDATE connect_tokens SET used = 1 WHERE token = ?", (token,)
        )
        await db.commit()
        return row["instagram_user_id"]


                                                                 

async def is_processed(message_id: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM processed_messages WHERE message_id = ?", (message_id,)
        ) as cur:
            return (await cur.fetchone()) is not None


async def mark_processed(message_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO processed_messages (message_id) VALUES (?)",
            (message_id,),
        )
        await db.commit()


async def cleanup_old_processed(days: int = 7):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM processed_messages WHERE processed_at < datetime('now', ?)",
            (f"-{days} days",),
        )
        await db.commit()
