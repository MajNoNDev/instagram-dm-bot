import asyncio
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from aiogram import Bot

from .config import Config
from . import database as db

logger = logging.getLogger(__name__)


async def send_backup(bot: Bot):
    try:
        backup_path = Config.TMP_DIR / "backup_bot.db"
        shutil.copy2(str(Config.DB_FILE), str(backup_path))
        from aiogram.types import FSInputFile
        f = FSInputFile(backup_path)
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        await bot.send_document(
            Config.ADMIN_TELEGRAM_ID,
            document=f,
            caption=f"💾 بکاپ دیتابیس — {now}",
        )
        backup_path.unlink(missing_ok=True)
        logger.info("بکاپ ارسال شد")
    except Exception as e:
        logger.error("خطا در ارسال بکاپ: %s", e)


async def send_nightly_stats(bot: Bot):
    try:
        counts = await db.count_users()
        now = datetime.now().strftime("%Y-%m-%d")
        text = (
            f"📊 آمار شبانه — {now}\n\n"
            f"👥 کل کاربران: {counts['total']}\n"
            f"✅ متصل به تلگرام: {counts['connected']}\n"
            f"❌ بدون تلگرام: {counts['total'] - counts['connected']}\n"
        )
        await bot.send_message(Config.ADMIN_TELEGRAM_ID, text)
    except Exception as e:
        logger.error("خطا در ارسال آمار: %s", e)


async def scheduler_loop(bot: Bot):
    logger.info("زمان‌بند شروع شد")
    backup_interval = 5 * 3600          
    elapsed = 0
    check_interval = 60                      

    while True:
        await asyncio.sleep(check_interval)
        elapsed += check_interval

                        
        if elapsed >= backup_interval:
            await send_backup(bot)
            elapsed = 0

                                    
        now = datetime.now()
        if now.hour == 0 and now.minute == 0:
            await send_nightly_stats(bot)
            await asyncio.sleep(61)                           
