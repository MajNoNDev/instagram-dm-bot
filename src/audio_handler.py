import asyncio
import logging
import re
from pathlib import Path
from typing import Optional

from shazamio import Shazam

from .config import Config

logger = logging.getLogger(__name__)


async def extract_audio_from_video(video_path: Path) -> Optional[Path]:
    try:
        import subprocess
        out_path = Config.TMP_DIR / f"audio_{video_path.stem}.mp3"
        cmd = [
            "ffmpeg", "-i", str(video_path),
            "-vn", "-acodec", "libmp3lame", "-q:a", "4",
            "-y", str(out_path)
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()
        if out_path.exists() and out_path.stat().st_size > 0:
            return out_path
        return None
    except Exception as e:
        logger.error("خطا در استخراج صدا: %s", e)
        return None


async def download_mp3(video_url: str) -> Optional[Path]:
    try:
        import yt_dlp
        import random, string
        rand = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
        out_template = str(Config.TMP_DIR / f"{Config.INSTAGRAM_USERNAME}-{rand}.%(ext)s")
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": out_template,
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
            "quiet": True,
            "no_warnings": True,
        }
        loop = asyncio.get_event_loop()
        result_path = None

        def _download():
            nonlocal result_path
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True)
                filename = ydl.prepare_filename(info)
                mp3_path = Path(filename).with_suffix(".mp3")
                if mp3_path.exists():
                    result_path = mp3_path

        await loop.run_in_executor(None, _download)
        return result_path
    except Exception as e:
        logger.error("خطا در دانلود MP3: %s", e)
        return None


async def recognize_song(audio_path: Path) -> Optional[dict]:
    wav_path = Path(audio_path).with_name(
        Path(audio_path).stem + "_shazam.wav"
    )

    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(audio_path),
            "-vn",
            "-ac", "1",
            "-ar", "44100",
            "-c:a", "pcm_s16le",
            "-t", "30",
            str(wav_path),
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()

        if proc.returncode != 0 or not wav_path.exists():
            error_text = stderr.decode(errors="replace")[-1500:]
            logger.error("خطا در تبدیل صدا به WAV: %s", error_text)
            return None

        shazam = Shazam()
        result = await shazam.recognize(str(wav_path))

        matches = result.get("matches", [])
        track = result.get("track", {})

        if not matches or not track:
            logger.info("Shazam: آهنگی در فایل پیدا نشد.")
            return None

        title = track.get("title", "نامشخص")
        subtitle = track.get("subtitle", "نامشخص")

        images = track.get("images", {})
        cover = images.get("coverarthq") or images.get("coverart", "")

        album = ""
        for section in track.get("sections", []):
            if section.get("type") == "SONG":
                for meta in section.get("metadata", []):
                    if meta.get("title") == "Album":
                        album = meta.get("text", "")
                        break

        return {
            "title": title,
            "artist": subtitle,
            "album": album,
            "cover": cover,
        }

    except Exception as e:
        logger.error("خطا در شناسایی آهنگ: %s", e)
        return None

    finally:
        try:
            if wav_path.exists():
                wav_path.unlink()
        except Exception as e:
            logger.warning("حذف فایل WAV موقت ناموفق بود: %s", e)
