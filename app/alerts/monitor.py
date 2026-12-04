import asyncio
import logging

from app.alerts.service import AlertService
from app.markets.service import MarketService

logger = logging.getLogger(__name__)


async def watch_price_alerts(bot, database, market_service: MarketService,
                             interval_seconds: int = 15) -> None:
    alerts = AlertService(database)
    while True:
        try:
            active = await alerts.active()
            for alert in active:
                snapshots = await market_service.spot_all(alert["symbol"])
                target = float(alert["target_price"])
                crossed = next(
                    (
                        snapshot for snapshot in snapshots
                        if snapshot.price is not None and (
                            float(snapshot.price) >= target
                            if alert["direction"] == "above"
                            else float(snapshot.price) <= target
                        )
                    ),
                    None,
                )
                if crossed is None:
                    continue
                price = float(crossed.price)
                # Deactivate before sending so a restart cannot duplicate a crossing.
                await alerts.mark_triggered(int(alert["id"]))
                try:
                    await bot.send_message(
                        chat_id=int(alert["chat_id"]),
                        text=(
                            "🔔 PRICE ALERT TRIGGERED\n\n"
                            f"🪙 {alert['symbol']}\n"
                            f"🎯 Target: {target:g} USDT\n"
                            f"💵 Current: {price:g} USDT\n"
                            f"🔎 Source: {crossed.source}"
                        ),
                    )
                except Exception:
                    logger.exception("Failed sending alert %s", alert["id"])
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Price alert watcher iteration failed")
        await asyncio.sleep(interval_seconds)
