                      
import getpass
import os
import sys
from pathlib import Path

                      
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

from instagrapi import Client
from instagrapi.exceptions import (
    ChallengeRequired,
    TwoFactorRequired,
    BadPassword,
)

SESSION_FILE = Path("session.json")


def main():
    print("=" * 55)
    print("  Instagram login and session setup")
    print("=" * 55)

    username = os.getenv("INSTAGRAM_USERNAME") or input("Instagram username: ").strip()
    password = os.getenv("INSTAGRAM_PASSWORD") or getpass.getpass("Password (hidden): ")

    cl = Client()

                                        
    if SESSION_FILE.exists():
        print("\n📂 Existing session found. Testing it...")
        try:
            cl.load_settings(str(SESSION_FILE))
            cl.login(username, password)
            cl.dump_settings(str(SESSION_FILE))
            os.chmod(str(SESSION_FILE), 0o600)
            print("✅ The session is valid. No new login is needed.")
            _test_dm(cl)
            return
        except Exception:
            print("⚠️  The session has expired. Logging in again...")
            cl = Client()

          
    print("\n🔑 Logging in...")
    try:
        cl.login(username, password)
        _save_session(cl)
        print("✅ Login successful!")
        _test_dm(cl)

    except TwoFactorRequired:
        print("\n📱 Two-factor authentication is enabled.")
        code = input("6-digit 2FA code: ").strip()
        try:
            cl.login(username, password, verification_code=code)
            _save_session(cl)
            print("✅ 2FA login successful!")
            _test_dm(cl)
        except Exception as e:
            print(f"❌ 2FA error: {e}")
            sys.exit(1)

    except ChallengeRequired:
        print("\n⚠️  Instagram requested a security challenge.")
        print()
        print("=" * 55)
        print("  How to resolve the challenge")
        print("=" * 55)
        print("""
1. Log in to Instagram with this account in a browser or the app
2. Complete the security verification steps (email, SMS, or phone confirmation)
3. After a successful browser login, run this script again

Note: If your server IP is unfamiliar to Instagram, use a suitable proxy.
""")
        sys.exit(1)

    except BadPassword:
        print("❌ Incorrect password.")
        sys.exit(1)

    except Exception as e:
        print(f"❌ Unknown error: {e}")
        sys.exit(1)


def _save_session(cl: Client):
    cl.dump_settings(str(SESSION_FILE))
    os.chmod(str(SESSION_FILE), 0o600)
    print(f"💾 Session saved to {SESSION_FILE} ")


def _test_dm(cl: Client):
    print("\n📬 Testing inbox access...")
    try:
        threads = cl.direct_threads(amount=5)
        print(f"✅ Inbox received. Number of threads: {len(threads)}")
        for t in threads[:3]:
            last = t.messages[0].item_type if t.messages else "empty"
            print(f"   • {t.thread_title[:40]:40s} → last message: {last}")
    except Exception as e:
        print(f"⚠️  Inbox error: {e}")


if __name__ == "__main__":
    main()
