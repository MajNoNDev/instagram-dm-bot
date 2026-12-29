                      
import asyncio
import logging
import sys
from datetime import datetime, timezone

from src.config import Config
from src import database as db
from src.instagram_client import InstagramClient
from src.telegram_bot import create_bot, create_dispatcher
from src.dm_processor import DMProcessor, polling_loop
from src.scheduler import scheduler_loop

logger = logging.getLogger(__name__)


async def main():
    Config.setup_logging()
    logger.info("=" * 50)
    logger.info("Instagram DM → Telegram Bot شروع شد")
    logger.info("=" * 50)

    await db.init_db()

    ig_client = InstagramClient()
    try:
        ig_client.login(Config.INSTAGRAM_USERNAME, Config.INSTAGRAM_PASSWORD)
    except Exception as e:
        logger.critical("ورود به اینستاگرام ناموفق: %s", e)
        sys.exit(1)

    bot = create_bot()
    dp = create_dispatcher()
    processor = DMProcessor(ig_client, bot)

    started_at = datetime.now(timezone.utc)
    dm_task = asyncio.create_task(
        polling_loop(ig_client, processor, started_at)
    )
    sched_task = asyncio.create_task(scheduler_loop(bot))

    logger.info("ربات تلگرام شروع به کار کرد ✓")
    try:
        await dp.start_polling(bot, ig_client=ig_client, allowed_updates=dp.resolve_used_update_types())
    finally:
        dm_task.cancel()
        sched_task.cancel()
        try:
            await asyncio.gather(dm_task, sched_task, return_exceptions=True)
        except Exception:
            pass
        await bot.session.close()
        logger.info("برنامه متوقف شد.")


if __name__ == "__main__":
    asyncio.run(main())
