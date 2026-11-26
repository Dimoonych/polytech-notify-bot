import logging
import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters

from config import BOT_TOKEN, NOTIFY_CHECK_INTERVAL
from handlers import (
    group_cmd,
    handle_text,
    help_cmd,
    notify_cmd,
    notify_off,
    notify_on,
    settings_cmd,
    start,
    today_cmd,
    tomorrow_cmd,
    week_cmd,
)
from keyboards import BOT_COMMANDS
from notifications import check_notifications
from email_handlers import email_cmd, email_confirm, email_switch
from notes import note_cmd, notes_cmd, note_del
from ui_flows import callback


async def post_init(application: Application) -> None:
    await application.bot.set_my_commands(BOT_COMMANDS)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def main() -> None:
    if not BOT_TOKEN:
        logger.error("Укажите BOT_TOKEN в файле .env")
        sys.exit(1)

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("settings", settings_cmd))
    app.add_handler(CommandHandler("group", group_cmd))
    app.add_handler(CommandHandler("today", today_cmd))
    app.add_handler(CommandHandler("tomorrow", tomorrow_cmd))
    app.add_handler(CommandHandler("week", week_cmd))
    app.add_handler(CommandHandler("notify", notify_cmd))
    app.add_handler(CommandHandler("notify_on", notify_on))
    app.add_handler(CommandHandler("notify_off", notify_off))
    app.add_handler(CommandHandler("email", email_cmd))
    app.add_handler(CommandHandler("email_confirm", email_confirm))
    app.add_handler(CommandHandler("email_on", email_switch))
    app.add_handler(CommandHandler("email_off", email_switch))
    app.add_handler(CommandHandler("email_forget", email_switch))
    app.add_handler(CommandHandler("note", note_cmd))
    app.add_handler(CommandHandler("notes", notes_cmd))
    app.add_handler(CommandHandler("note_del", note_del))
    app.add_handler(CallbackQueryHandler(callback,pattern=r'^(email:|note:)'))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
    )

    app.job_queue.run_repeating(
        check_notifications,
        interval=NOTIFY_CHECK_INTERVAL,
        first=15,
        name="lesson_notifications",
    )

    logger.info("Бот запущен")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
