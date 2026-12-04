import logging
from telegram.ext import Application

from app.config import get_settings
from app.logging_config import configure_logging
from app.storage.database import Database
from app.bot.commands import register_handlers
from app.trackers.manager import TrackerManager

logger = logging.getLogger(__name__)


def build_application(token: str) -> Application:
    application = Application.builder().token(token).build()
    register_handlers(application)
    return application


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    if not settings.telegram_bot_token:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and add your BotFather token."
        )

    database = Database(settings.database_path)
    import asyncio
    asyncio.run(database.initialize())

    application = build_application(settings.telegram_bot_token)
    application.bot_data["settings"] = settings
    application.bot_data["database"] = database
    application.bot_data["tracker_manager"] = TrackerManager()

    logger.info("Starting Price Checker Python bot")
    application.run_polling(allowed_updates=["message", "callback_query"])
