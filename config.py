import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
REPO_ROOT = ROOT_DIR.parent
load_dotenv(REPO_ROOT / ".env")
load_dotenv(ROOT_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
# Расписание Политеха — по московскому времени
TIMEZONE = ZoneInfo(os.getenv("BOT_TIMEZONE", "Europe/Moscow"))
HASH_SALT_PATH = ROOT_DIR / "hash_salt.txt"
DB_PATH = Path(os.getenv("BOT_DB_PATH", str(ROOT_DIR / "bot_data.db")))

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.yandex.ru")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER).strip()
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "ssl").lower()

DEFAULT_NOTIFY_MINUTES = 15
GROUPS_CACHE_TTL = 3600
SCHEDULE_CACHE_TTL = 1800
NOTIFY_CHECK_INTERVAL = 60
