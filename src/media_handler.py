import logging
import os
import time
from pathlib import Path
from typing import Optional

from aiogram import Bot
from aiogram.types import FSInputFile, InlineKeyboardMarkup

from .config import Config

logger = logging.getLogger(__name__)
MAX_BYTES = Config.MAX_FILE_SIZE_MB * 1024 * 1024


def file_size_mb(path: Path) -> float:
    return path.stat().st_size / (1024 * 1024)


def cleanup_file(path: Path):
    try:
        if path.exists():
            path.unlink()
    except Exception as e:
        logger.warning("خطا در حذف فایل %s: %s", path, e)


def cleanup_old_tmp(max_age_seconds: int = 3600):
    now = time.time()
    for f in Config.TMP_DIR.glob("*"):
        if f.is_file() and (now - f.stat().st_mtime) > max_age_seconds:
            cleanup_file(f)


async def send_media_to_telegram(
    bot: Bot,
    telegram_user_id: int,
    paths: list[Path],
    caption: str = "",
    keyboard: Optional[InlineKeyboardMarkup] = None,
) -> bool:
    if not paths:
        return False

    success = False
    for i, path in enumerate(paths):
        if not path.exists():
            continue

        size_mb = file_size_mb(path)
        if size_mb > Config.MAX_FILE_SIZE_MB:
            await bot.send_message(
                telegram_user_id,
                f"⚠️ فایل {size_mb:.1f}MB بزرگ‌تر از حد مجاز است.",
            )
            cleanup_file(path)
            continue

        suffix = path.suffix.lower()
                                     
        kb = keyboard if i == 0 else None
        cap = caption[:1024] if caption and i == 0 else None

        try:
            file_input = FSInputFile(path)
            if suffix in (".mp4", ".mov", ".avi", ".mkv"):
                await bot.send_video(
                    telegram_user_id, video=file_input,
                    caption=cap, reply_markup=kb,
                )
            elif suffix in (".jpg", ".jpeg", ".png", ".webp"):
                await bot.send_photo(
                    telegram_user_id, photo=file_input,
                    caption=cap, reply_markup=kb,
                )
            else:
                await bot.send_document(
                    telegram_user_id, document=file_input,
                    caption=cap, reply_markup=kb,
                )
            success = True
        except Exception as e:
            logger.error("خطا در ارسال %s: %s", path, e)
                                                                             
                                                                  

    return success
