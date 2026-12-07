import logging

from telegram import Update
from telegram.ext import Application

from app.alerts.monitor import watch_price_alerts
from app.blockchain.address_scanner import BscAddressScanner
from app.bot.commands import register_handlers
from app.config import get_settings
from app.logging_config import configure_logging
from app.markets.listings import MarketListingScanner
from app.markets.service import MarketService
from app.storage.database import Database
from app.trackers.alpha_airdrop_lifecycle import AlphaAirdropLifecycle
from app.trackers.alpha_tge_lifecycle import AlphaTgeLifecycle
from app.trackers.binance_announcements import BinanceAnnouncementScanner
from app.trackers.booster_lifecycle import BoosterLifecycle
from app.trackers.manager import TrackerManager
from app.trackers.okx_announcements import OKXAnnouncementScanner
from app.trackers.pancakeswap_frontend import PancakeSwapFrontendMonitor

logger = logging.getLogger(__name__)


async def post_init(application: Application) -> None:
    database = application.bot_data["database"]
    settings = application.bot_data["settings"]
    await database.initialize()
    market_service = MarketService(settings.coinmarketcap_api_key)
    application.bot_data["market_service"] = market_service

    airdrop_lifecycle = AlphaAirdropLifecycle(database, application.bot)
    tge_lifecycle = AlphaTgeLifecycle(database, application.bot, market_service)
    booster_lifecycle = BoosterLifecycle(database, application.bot)
    await airdrop_lifecycle.initialize()
    await tge_lifecycle.initialize()
    await booster_lifecycle.initialize()
    application.bot_data["alpha_airdrop_lifecycle"] = airdrop_lifecycle
    application.bot_data["alpha_tge_lifecycle"] = tge_lifecycle
    application.bot_data["booster_lifecycle"] = booster_lifecycle

    manager: TrackerManager = application.bot_data["tracker_manager"]
    manager.register("market-listings", MarketListingScanner(market_service, database).run)
    manager.register(
        "price-alerts",
        lambda: watch_price_alerts(application.bot, database, market_service, interval_seconds=15),
    )
    manager.register(
        "binance-announcements",
        BinanceAnnouncementScanner(
            application.bot,
            database,
            alpha_lifecycle=airdrop_lifecycle,
            booster_lifecycle=booster_lifecycle,
            market_service=market_service,
        ).run,
    )
    manager.register(
        "okx-announcements",
        OKXAnnouncementScanner(application.bot, database).run,
    )
    manager.register(
        "bsc-address-history",
        BscAddressScanner(
            database,
            settings.bsc_rpc_url,
            settings.bscscan_api_key,
            bot=application.bot,
            market_service=market_service,
            ws_url=settings.bsc_wss_url,
            alpha_airdrop_lifecycle=airdrop_lifecycle,
            bsctrace_api_key=settings.bsctrace_api_key,
            bsctrace_history_lookback_blocks=settings.bsctrace_history_lookback_blocks,
        ).run,
    )
    manager.register(
        "pancakeswap-frontend-network",
        PancakeSwapFrontendMonitor(
            database, alpha_tge_lifecycle=tge_lifecycle, market_service=market_service
        ).run,
    )
    manager.register("alpha-tge-onchain-progress", tge_lifecycle.run_onchain_progress_loop)
    manager.register("alpha-tge-live-time", tge_lifecycle.run_time_status_loop)
    manager.register("booster-live-time", booster_lifecycle.run_time_status_loop)
    manager.register("alpha-airdrop-reminders", airdrop_lifecycle.run_reminder_loop)
    manager.register("alpha-airdrop-claim-progress", airdrop_lifecycle.run_claim_progress_loop)
    await manager.start()
    logger.info("Application startup completed")


async def post_shutdown(application: Application) -> None:
    manager: TrackerManager = application.bot_data["tracker_manager"]
    await manager.stop()
    market_service = application.bot_data.get("market_service")
    if market_service is not None:
        await market_service.close()
    logger.info("Application shutdown completed")


def build_application(token: str) -> Application:
    application = (
        Application.builder().token(token).post_init(post_init).post_shutdown(post_shutdown).build()
    )
    register_handlers(application)
    return application


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if not settings.telegram_bot_token:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and add your BotFather token."
        )

    application = build_application(settings.telegram_bot_token)
    application.bot_data["settings"] = settings
    application.bot_data["database"] = Database(settings.database_path)
    application.bot_data["tracker_manager"] = TrackerManager()

    logger.info("Starting Price Checker Python bot")
    application.run_polling(
        allowed_updates=[
            Update.MESSAGE,
            Update.CALLBACK_QUERY,
            Update.MY_CHAT_MEMBER,
            Update.CHAT_MEMBER,
        ]
    )
