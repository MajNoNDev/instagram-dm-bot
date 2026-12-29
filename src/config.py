import os
import logging
from pathlib import Path
from dotenv import load_dotenv

                    
BASE_DIR = Path(__file__).parent.parent
load_dotenv(BASE_DIR / ".env")


def _require(key: str) -> str:
    val = os.getenv(key)
    if not val:
        raise ValueError(f"متغیر محیطی اجباری '{key}' تنظیم نشده است.")
    return val


class Config:
                
    INSTAGRAM_USERNAME: str = _require("INSTAGRAM_USERNAME")
    INSTAGRAM_PASSWORD: str = _require("INSTAGRAM_PASSWORD")

            
    TELEGRAM_BOT_TOKEN: str = _require("TELEGRAM_BOT_TOKEN")
    ADMIN_TELEGRAM_ID: int = int(_require("ADMIN_TELEGRAM_ID"))
    TELEGRAM_BOT_USERNAME: str = _require("TELEGRAM_BOT_USERNAME")

           
    CHECK_FOLLOWER: bool = os.getenv("CHECK_FOLLOWER", "false").lower() == "true"
    DM_MODE: str = os.getenv("DM_MODE", "polling")                            
    POLL_INTERVAL: int = int(os.getenv("POLL_INTERVAL", "60"))
    MAX_FILE_SIZE_MB: int = int(os.getenv("MAX_FILE_SIZE_MB", "50"))

            
    BASE_DIR: Path = BASE_DIR
    TMP_DIR: Path = Path(os.getenv("TMP_DIR", "/tmp/igbot_media"))
    SESSION_FILE: Path = BASE_DIR / "session.json"
    DB_FILE: Path = BASE_DIR / "bot.db"

         
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: str = os.getenv("LOG_FILE", str(BASE_DIR / "bot.log"))

    @classmethod
    def setup_logging(cls):
        log_dir = Path(cls.LOG_FILE).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        cls.TMP_DIR.mkdir(parents=True, exist_ok=True)

        logging.basicConfig(
            level=getattr(logging, cls.LOG_LEVEL, logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            handlers=[
                logging.StreamHandler(),
                logging.FileHandler(cls.LOG_FILE, encoding="utf-8"),
            ],
        )
