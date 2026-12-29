import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

                               
os.environ.setdefault("INSTAGRAM_USERNAME", "test_user")
os.environ.setdefault("INSTAGRAM_PASSWORD", "test_pass")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "123:test")
os.environ.setdefault("ADMIN_TELEGRAM_ID", "12345")
os.environ.setdefault("TELEGRAM_BOT_USERNAME", "test_bot")


                                         

async def test_database():
                             
    import tempfile, aiosqlite
    from src.config import Config

    tmp = tempfile.mktemp(suffix=".db")
    Config.DB_FILE = Path(tmp)

                             
    import importlib
    import src.database as db_module
    db_module.DB_PATH = tmp
    importlib.reload(db_module)
    from src import database as db

    await db.init_db()
    print("✅ init_db موفق")

               
    await db.upsert_instagram_user("ig_123", "testuser")
    user = await db.get_user_by_instagram("ig_123")
    assert user is not None
    assert user["instagram_username"] == "testuser"
    print("✅ upsert_instagram_user موفق")

                  
    await db.link_telegram("ig_123", 999)
    user = await db.get_user_by_telegram(999)
    assert user is not None
    assert user["instagram_user_id"] == "ig_123"
    print("✅ link_telegram موفق")

                
    token = await db.create_connect_token("ig_456")
    assert len(token) > 20
    ig_id = await db.consume_connect_token(token)
    assert ig_id == "ig_456"
    print("✅ token create/consume موفق")

                                           
    ig_id2 = await db.consume_connect_token(token)
    assert ig_id2 is None
    print("✅ یک‌بار مصرف بودن توکن تأیید شد")

                     
    await db.mark_processed("msg_001")
    assert await db.is_processed("msg_001") is True
    assert await db.is_processed("msg_002") is False
    print("✅ mark_processed / is_processed موفق")

          
    counts = await db.count_users()
    assert counts["total"] >= 1
    print(f"✅ count_users: {counts}")

               
    await db.unlink_telegram(999)
    user = await db.get_user_by_telegram(999)
    assert user is None
    print("✅ unlink_telegram موفق")

    Path(tmp).unlink(missing_ok=True)
    print("\n🎉 همه تست‌های دیتابیس موفق بودند!")


                                        

def test_config():
    from src.config import Config
    assert Config.INSTAGRAM_USERNAME == "test_user"
    assert Config.POLL_INTERVAL >= 10
    assert Config.MAX_FILE_SIZE_MB >= 1
    print("✅ Config بارگذاری شد")


                                        

async def test_media_handler():
    from src.media_handler import file_size_mb, cleanup_file
    import tempfile

                              
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
        f.write(b"0" * 1024)
        tmp_path = Path(f.name)

    size = file_size_mb(tmp_path)
    assert 0 < size < 1
    cleanup_file(tmp_path)
    assert not tmp_path.exists()
    print("✅ media_handler: file_size_mb و cleanup_file موفق")


                                        

if __name__ == "__main__":
    print("=" * 50)
    print("  اجرای تست‌های پایه")
    print("=" * 50)

    test_config()
    asyncio.run(test_database())
    asyncio.run(test_media_handler())

    print("\n✅ همه تست‌ها موفق بودند!")
