import logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from .config import Config
from . import database as db
from .dm_processor import callback_router

logger = logging.getLogger(__name__)
router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) > 1 and args[1].startswith("connect_"):
        token = args[1][len("connect_"):]
        await _handle_connect_token(message, token)
        return

    user = await db.get_user_by_telegram(message.from_user.id)
    if user and user.get("instagram_user_id"):
        ig = user.get("instagram_username", user["instagram_user_id"])
        await message.answer(f"👋 سلام! حساب @{ig} متصل است.\nدستورات: /help")
    else:
        await message.answer(
            "👋 سلام! به ربات DM→تلگرام خوش آمدید.\n\n"
            "برای اتصال، یک پست به دایرکت پیج ارسال کنید.\nدستورات: /help"
        )


async def _handle_connect_token(message: Message, token: str):
    instagram_user_id = await db.consume_connect_token(token)
    if not instagram_user_id:
        await message.answer(
            "❌ لینک نامعتبر یا منقضی شده.\n"
            "دوباره یک پست به دایرکت ارسال کنید."
        )
        return

    await db.link_telegram(instagram_user_id, message.from_user.id)
    user_data = await db.get_user_by_instagram(instagram_user_id)
    ig_username = user_data.get("instagram_username", instagram_user_id) if user_data else instagram_user_id

    await message.answer(
        f"✅ حساب اینستاگرام @{ig_username} با موفقیت متصل شد!\n\n"
        "از این پس محتوایی که به دایرکت پیج ارسال می‌کنید اینجا دریافت خواهید کرد. 🎉"
    )
    logger.info("متصل شد: ig=%s tg=%s", instagram_user_id, message.from_user.id)
                                                         


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "📖 دستورات کاربر:\n\n"
        "/status — وضعیت اتصال\n"
        "/connect — راهنمای اتصال\n"
        "/disconnect — قطع اتصال\n"
        "/help — این راهنما"
    )


@router.message(Command("status"))
async def cmd_status(message: Message):
    user = await db.get_user_by_telegram(message.from_user.id)
    if user and user.get("instagram_user_id"):
        ig = user.get("instagram_username", user["instagram_user_id"])
        await message.answer(f"✅ متصل\n📸 اینستاگرام: @{ig}")
    else:
        await message.answer("❌ متصل نیست\n\nیک پست به دایرکت پیج ارسال کنید.")


@router.message(Command("connect"))
async def cmd_connect(message: Message):
    await message.answer(
        "برای اتصال:\n\n"
        "1️⃣ اینستاگرام را باز کنید\n"
        "2️⃣ یک پست یا Reel را انتخاب کنید\n"
        "3️⃣ به دایرکت پیج Creator ارسال کنید\n"
        "4️⃣ روی لینکی که می‌فرستیم کلیک کنید\n\n"
        "🔒 لینک ۳۰ دقیقه اعتبار دارد."
    )


@router.message(Command("disconnect"))
async def cmd_disconnect(message: Message):
    user = await db.get_user_by_telegram(message.from_user.id)
    if not user or not user.get("instagram_user_id"):
        await message.answer("شما از قبل متصل نیستید.")
        return
    await db.unlink_telegram(message.from_user.id)
    await message.answer("✅ اتصال قطع شد.")


def _is_admin(message: Message) -> bool:
    return message.from_user.id == Config.ADMIN_TELEGRAM_ID


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    if not _is_admin(message):
        await message.answer("⛔ دسترسی ندارید.")
        return
    counts = await db.count_users()
    await message.answer(
        f"📊 آمار:\n"
        f"👥 کل: {counts['total']}\n"
        f"✅ متصل: {counts['connected']}\n"
        f"❌ بدون تلگرام: {counts['total'] - counts['connected']}"
    )


@router.message(Command("users"))
async def cmd_users(message: Message):
    if not _is_admin(message):
        await message.answer("⛔ دسترسی ندارید.")
        return
    users = await db.get_all_users(limit=20)
    if not users:
        await message.answer("هیچ کاربری ثبت نشده.")
        return
    lines = ["👥 کاربران:\n"]
    for u in users:
        ig = u.get("instagram_username") or u["instagram_user_id"]
        tg = u.get("telegram_user_id")
        lines.append(f"{'✅' if tg else '❌'} @{ig} → {tg or '—'}")
    await message.answer("\n".join(lines))


@router.message(Command("logs"))
async def cmd_logs(message: Message):
    if not _is_admin(message):
        await message.answer("⛔ دسترسی ندارید.")
        return
    try:
        with open(Config.LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        last = "".join(lines[-30:])[-4000:]
        await message.answer(f"<pre>{last}</pre>", parse_mode="HTML")
    except FileNotFoundError:
        await message.answer("فایل لاگ یافت نشد.")


def create_bot() -> Bot:
    return Bot(token=Config.TELEGRAM_BOT_TOKEN)


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(callback_router)
    dp.include_router(router)
    return dp
