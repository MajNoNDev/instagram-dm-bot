import asyncio
import secrets
import logging
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from aiogram.types import FSInputFile
from aiogram import Bot, F, Router
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)

from .config import Config
from . import database as db
from .instagram_client import InstagramClient
from .media_handler import send_media_to_telegram, cleanup_old_tmp
from .audio_handler import recognize_song, extract_audio_from_video as video_to_wav

logger = logging.getLogger(__name__)

_last_send: dict[int, float] = defaultdict(float)
FLOOD_INTERVAL = 5.0
_post_cache: dict[str, dict] = {}


def _keyboard_connected(post_url: str, msg_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="لینک پست",
            url=post_url,
            icon_custom_emoji_id="5474348994605891991",
            style="primary",
        )],
        [InlineKeyboardButton(
            text="دریافت آهنگ",
            callback_data=f"shazam:{msg_key}",
            icon_custom_emoji_id="5470135030393090150",
            style="success",
        )],
    ])

async def _get_media_info(cl, video_url: str) -> tuple[str, str]:
    try:
        loop = asyncio.get_event_loop()
        match = re.search(r'/(reel|p)/([A-Za-z0-9_-]+)/', str(video_url))
        if not match:
            return "", ""
        code = match.group(2)
        pk = await loop.run_in_executor(None, lambda: cl.media_pk_from_code(code))
        info = await loop.run_in_executor(None, lambda: cl.media_info(pk))
        caption = info.caption_text or ""
        username = info.user.username if info.user else ""
        return caption, username
    except Exception as e:
        logger.warning("دریافت media_info ناموفق: %s", e)
        return "", ""


class DMProcessor:
    def __init__(self, ig_client: InstagramClient, bot: Bot):
        self.ig = ig_client
        self.bot = bot

    async def process_message(self, msg: dict):
        message_id = msg["message_id"]
        sender_id = msg["sender_user_id"]
        thread_id = msg["thread_id"]

        if await db.is_processed(message_id):
            return
        await db.mark_processed(message_id)

        logger.info("پیام جدید: type=%s sender=%s", msg.get("item_type"), sender_id)

        user_data = await db.get_user_by_instagram(sender_id)
        if not user_data:
            username = await self.ig.get_username(sender_id)
            await db.upsert_instagram_user(sender_id, username)
            user_data = await db.get_user_by_instagram(sender_id)

        ig_username = user_data.get("instagram_username", sender_id)
        telegram_user_id = user_data.get("telegram_user_id")

                                                                  
        is_follower = await self.ig.check_follower(sender_id)

        if not is_follower:
            await self._send_follow_request(
                thread_id, sender_id, ig_username, msg
            )
            return

        if not telegram_user_id:
            await self._send_connect_link(thread_id, sender_id, ig_username)
            return

                       
        since_last = time.time() - _last_send[telegram_user_id]
        if since_last < FLOOD_INTERVAL:
            await asyncio.sleep(FLOOD_INTERVAL - since_last)
        _last_send[telegram_user_id] = time.time()

        await self._deliver(msg, telegram_user_id, ig_username, thread_id)

    async def _send_follow_request(
        self, thread_id: str, sender_id: str, ig_username: str, msg: dict
    ):
        text = (
            f"سلام @{ig_username}! 👋\n\n"
            "اول پیج رو فالو کن 🙏\n"
            "بعد مجدد پست رو به دایرکت بفرست."
        )
        await self.ig.send_dm_text(thread_id, text)
        logger.info("Follow required; Instagram DM sent to %s", ig_username)

    async def _send_connect_link(self, thread_id: str, sender_id: str, ig_username: str):
        token = await db.create_connect_token(sender_id)
        link = f"https://t.me/{Config.TELEGRAM_BOT_USERNAME}?start=connect_{token}"
        text = (
            f"سلام @{ig_username}! 👋\n\n"
            f"ممنون که فالو کردی 🙏\n\n"
            f"برای دریافت محتوا در تلگرام روی لینک زیر کلیک کن:\n{link}\n\n"
            "⏱ لینک ۳۰ دقیقه اعتبار دارد."
        )
        await self.ig.send_dm_text(thread_id, text)
        logger.info("لینک اتصال برای %s ارسال شد", ig_username)

    async def _deliver(self, msg: dict, telegram_user_id: int, ig_username: str, thread_id: str):
        xma_share = msg.get("xma_share")
        media = msg.get("media")

        post_url = ""
        post_caption = ""
        post_owner = ""

        if xma_share:
            post_url = str(getattr(xma_share, "video_url", "") or "")
            post_caption, post_owner = await _get_media_info(self.ig.cl, post_url)
            if not post_owner:
                post_owner = getattr(xma_share, "header_title_text", "") or ""
        elif media:
            post_url = f"https://www.instagram.com/p/{getattr(media, 'code', '')}/"
            post_caption = getattr(media, "caption_text", "") or ""
            post_owner = getattr(media.user, "username", "") if hasattr(media, "user") else ""

        tg_user = await self.bot.get_chat(telegram_user_id)
        tg_name = tg_user.first_name or ig_username

        caption_parts = [f"بفرما {tg_name} عزیزم، ویدیو آماده‌ست 🎬\n"]
        if post_owner:
            caption_parts.append(f"👤 پست از: {post_owner}")
        if post_caption:
            caption_parts.append(f"\n📝 کپشن:\n{post_caption[:650]}")
        caption_parts.append("\n\n🎵 برای شناسایی آهنگ از دکمه زیر استفاده کن.")
        final_caption = "\n".join(caption_parts)[:1024]

        paths = None
        if xma_share:
            paths = await self.ig.download_xma(xma_share, ig_username=Config.INSTAGRAM_USERNAME)
        if not paths and media:
            paths = await self.ig.download_media(media, ig_username=Config.INSTAGRAM_USERNAME)

        msg_key = msg["message_id"][:20]
        _post_cache[msg_key] = {
            "video_path": str(paths[0]) if paths else "",
            "post_url": post_url,
            "ig_username": ig_username,
            "tg_name": tg_name,
            "thread_id": thread_id,
            "sender_id": msg["sender_user_id"],
        }

        keyboard = _keyboard_connected(post_url, msg_key) if post_url else None

        if paths:
            ok = await send_media_to_telegram(
                self.bot, telegram_user_id, paths, final_caption, keyboard=keyboard
            )
            if ok:
                await self.ig.send_dm_text(thread_id, "ارسال شد ✅")
            else:
                await self.bot.send_message(telegram_user_id, "❌ خطا در ارسال فایل.")
        else:
            text = f"{final_caption}\n\n🔗 {post_url}" if post_url else final_caption
            await self.bot.send_message(telegram_user_id, text, reply_markup=keyboard)
            await self.ig.send_dm_text(thread_id, "ارسال شد ✅")


                                                   

callback_router = Router()


@callback_router.callback_query(F.data.startswith("shazam:"))
async def cb_shazam(query: CallbackQuery):
    await query.answer("⏳ در حال شناسایی و آماده‌سازی آهنگ...")
    msg_key = query.data.split(":", 1)[1]
    info = _post_cache.get(msg_key)

    if not info:
        await query.message.answer("❌ اطلاعات پست یافت نشد.")
        return

    tg_name = info.get("tg_name", "")
    video_path = info.get("video_path", "")

    if not video_path or not Path(video_path).exists():
        await query.message.answer("❌ فایل ویدئو یافت نشد.")
        return

    mp3_path = None
    named_path = None

    try:
                                           
        result = await recognize_song(Path(video_path))

                              
        mp3_path = await video_to_wav(Path(video_path))
        if not mp3_path or not Path(mp3_path).exists():
            await query.message.answer("❌ استخراج صدای ویدئو ناموفق بود.")
            return

                                                    
        account = re.sub(r"[^a-zA-Z0-9_.-]", "", Config.INSTAGRAM_USERNAME)
        random_suffix = secrets.token_hex(4)
        named_path = Path(mp3_path).with_name(
            f"{account}-{random_suffix}.mp3"
        )

        Path(mp3_path).rename(named_path)
        mp3_path = named_path

        if result:
            caption = (
                f"🎵 آهنگ شناسایی‌شده\n"
                f"🎤 خواننده: {result.get('artist', 'نامشخص')}\n"
                f"🎼 عنوان: {result.get('title', 'نامشخص')}"
            )
            if result.get("album"):
                caption += f"\n💿 آلبوم: {result['album']}"
        else:
            caption = "🎵 صدای ویدئوی اینستاگرام\n❌ آهنگ شناسایی نشد."

        await query.message.answer_audio(
            audio=FSInputFile(str(named_path), filename=named_path.name),
            caption=caption,
            title=result.get("title", "Instagram audio") if result else "Instagram audio",
            performer=result.get("artist", "") if result else "",
        )

    except Exception as e:
        logger.error("خطا در ارسال یا شناسایی آهنگ: %s", e, exc_info=True)
        await query.message.answer("❌ در پردازش یا ارسال آهنگ خطایی رخ داد.")

    finally:
                                                             
        for temp_path in (named_path, mp3_path):
            try:
                if temp_path and Path(temp_path).exists():
                    Path(temp_path).unlink()
            except Exception as e:
                logger.warning("پاک کردن MP3 موقت ناموفق بود: %s", e)


                                                   

def _message_is_after_start(msg: dict, started_at: datetime) -> bool:
    timestamp = msg.get("timestamp")

    try:
        if isinstance(timestamp, datetime):
            parsed = timestamp
        elif isinstance(timestamp, (int, float)):
            parsed = datetime.fromtimestamp(timestamp, timezone.utc)
        elif isinstance(timestamp, str):
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        else:
            return False

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        else:
            parsed = parsed.astimezone(timezone.utc)

        return parsed > started_at
    except (ValueError, TypeError, OverflowError):
        return False


async def polling_loop(
    ig_client: InstagramClient,
    processor: DMProcessor,
    started_at: datetime,
):
    logger.info("حلقه Polling شروع شد؛ فقط پیام‌های بعد از زمان شروع پردازش می‌شوند")
    cleanup_counter = 0
    while True:
        try:
            messages = await ig_client.poll_inbox()
            for msg in messages:
                if not _message_is_after_start(msg, started_at):
                    continue
                await processor.process_message(msg)
            cleanup_counter += 1
            if cleanup_counter >= 30:
                cleanup_old_tmp()
                await db.cleanup_old_processed()
                cleanup_counter = 0
        except Exception as e:
            logger.error("خطا در polling loop: %s", e, exc_info=True)
        await asyncio.sleep(Config.POLL_INTERVAL)
