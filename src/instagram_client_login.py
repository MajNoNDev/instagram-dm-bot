from instagrapi import Client
from urllib.parse import unquote
import os
from dotenv import load_dotenv
load_dotenv()

cl = Client()
sessionid = unquote(os.getenv('INSTAGRAM_SESSIONID', ''))
if sessionid:
    cl.login_by_sessionid(sessionid)
else:
    cl.login(os.getenv('INSTAGRAM_USERNAME'), os.getenv('INSTAGRAM_PASSWORD'))

cl.dump_settings('session.json')
os.chmod('session.json', 0o600)
print('✅ Session آماده است')
