import asyncio
import logging
import os
import re
from pathlib import Path
from typing import Optional

from instagrapi import Client
from .config import Config

logger = logging.getLogger(__name__)


class InstagramClient:
    def __init__(self):
        self.cl = Client()
        self._logged_in = False

    def login(self, username: str, password: str, verification_code: str = "") -> bool:
        session_path = str(Config.SESSION_FILE)
        if Path(session_path).exists():
            logger.info("Session ذخیره‌شده پیدا شد...")
            try:
                self.cl.load_settings(session_path)
                self.cl.login(username, password)
                self.cl.dump_settings(session_path)
                self._logged_in = True
                logger.info("ورود موفق با Session ✓")
                return True
            except Exception:
                logger.warning("Session منقضی، ورود مجدد...")
                self.cl = Client()
        try:
            kwargs = {}
            if verification_code:
                kwargs["verification_code"] = verification_code
            self.cl.login(username, password, **kwargs)
            self.cl.dump_settings(session_path)
            os.chmod(session_path, 0o600)
            self._logged_in = True
            logger.info("ورود موفق ✓")
            return True
        except Exception as e:
            logger.error("ورود ناموفق: %s", e)
            raise

    def is_logged_in(self) -> bool:
        return self._logged_in

    def disconnect_realtime(self):
        pass

    async def poll_inbox(self) -> list[dict]:
        loop = asyncio.get_event_loop()
        threads = await loop.run_in_executor(
            None, lambda: self.cl.direct_threads(amount=20)
        )
        new_messages = []
        for thread in threads:
            for msg in thread.messages:
                if msg.item_type in (
                    "xma_clip", "xma_media_share", "xma_reel_share",
                    "media_share", "clip", "xma_reel_mention"
                ):
                    new_messages.append({
                        "message_id": msg.id,
                        "thread_id": thread.id,
                        "sender_user_id": str(msg.user_id),
                        "xma_share": getattr(msg, "xma_share", None),
                        "media": getattr(msg, "media_share", None) or getattr(msg, "clip", None),
                        "item_type": msg.item_type,
                        "timestamp": msg.timestamp,
                    })
        return new_messages

    def _make_filename(self, ig_username: str, ext: str) -> Path:
        import random, string
        rand = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
        name = f"{Config.INSTAGRAM_USERNAME}-{rand}{ext}"
        return Config.TMP_DIR / name

    async def download_xma(self, xma_share, ig_username: str = "") -> Optional[list[Path]]:
        loop = asyncio.get_event_loop()
        tmp = Config.TMP_DIR
        paths = []

        try:
            video_url = getattr(xma_share, "video_url", None)
            if video_url:
                match = re.search(r'/(reel|p)/([A-Za-z0-9_-]+)/', str(video_url))
                if match:
                    shortcode = match.group(2)
                    try:
                        pk = await loop.run_in_executor(
                            None, lambda: self.cl.media_pk_from_code(shortcode)
                        )
                                              
                        raw_path = await loop.run_in_executor(
                            None, lambda: self.cl.video_download(pk, folder=tmp)
                        )
                                        
                        new_path = self._make_filename(ig_username or Config.INSTAGRAM_USERNAME, raw_path.suffix)
                        raw_path.rename(new_path)
                        paths.append(new_path)
                        return paths
                    except Exception as e:
                        logger.warning("دانلود با pk ناموفق: %s", e)

                                      
                preview_url = getattr(xma_share, "preview_url", None)
                if preview_url:
                    import httpx
                    async with httpx.AsyncClient() as client:
                        r = await client.get(preview_url, timeout=30)
                        if r.status_code == 200:
                            fname = self._make_filename(ig_username or Config.INSTAGRAM_USERNAME, ".jpg")
                            fname.write_bytes(r.content)
                            paths.append(fname)
                            return paths

            return None
        except Exception as e:
            logger.error("خطا در download_xma: %s", e)
            return None

    async def download_media(self, media, ig_username: str = "") -> Optional[list[Path]]:
        loop = asyncio.get_event_loop()
        tmp = Config.TMP_DIR
        paths = []
        try:
            if media is None:
                return None
            media_type = getattr(media, "media_type", None)
            if media_type == 1:
                raw = await loop.run_in_executor(
                    None, lambda: self.cl.photo_download(media.pk, folder=tmp)
                )
                new = self._make_filename(ig_username or Config.INSTAGRAM_USERNAME, raw.suffix)
                raw.rename(new)
                paths.append(new)
            elif media_type == 2:
                raw = await loop.run_in_executor(
                    None, lambda: self.cl.video_download(media.pk, folder=tmp)
                )
                new = self._make_filename(ig_username or Config.INSTAGRAM_USERNAME, raw.suffix)
                raw.rename(new)
                paths.append(new)
            elif media_type == 8:
                for resource in media.resources:
                    if resource.media_type == 1:
                        raw = await loop.run_in_executor(
                            None, lambda r=resource: self.cl.photo_download(r.pk, folder=tmp)
                        )
                    else:
                        raw = await loop.run_in_executor(
                            None, lambda r=resource: self.cl.video_download(r.pk, folder=tmp)
                        )
                    new = self._make_filename(ig_username or Config.INSTAGRAM_USERNAME, raw.suffix)
                    raw.rename(new)
                    paths.append(new)
            return paths if paths else None
        except Exception as e:
            logger.error("خطا در دانلود media: %s", e)
            return None

    async def get_username(self, user_id: str) -> str:
        loop = asyncio.get_event_loop()
        try:
            info = await loop.run_in_executor(None, lambda: self.cl.user_info(user_id))
            return info.username
        except Exception:
            return user_id

    async def send_dm_text(self, thread_id: str, text: str):
        loop = asyncio.get_event_loop()
        try:
            await loop.run_in_executor(
                None, lambda: self.cl.direct_send(text, thread_ids=[thread_id])
            )
        except Exception as e:
            logger.error("خطا در ارسال DM: %s", e)

    async def check_follower(self, user_id: str) -> bool:
        loop = asyncio.get_event_loop()
        try:
            status = await loop.run_in_executor(
                None,
                lambda: self.cl.user_friendship_v1(int(user_id))
            )

            followed_by = (
                status.get("followed_by", False)
                if isinstance(status, dict)
                else getattr(status, "followed_by", False)
            )

            logger.info(
                "وضعیت فالو user_id=%s followed_by=%s",
                user_id,
                followed_by
            )

            return bool(followed_by)

        except Exception as e:
            logger.warning("خطا در check_follower برای %s: %s", user_id, e)
            return False