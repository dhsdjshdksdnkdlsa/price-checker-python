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
                snapshot = await market_service.spot(alert["symbol"])
                if snapshot is None or snapshot.price is None:
                    continue
                price = float(snapshot.price)
                crossed = (
                    price >= float(alert["target_price"])
                    if alert["direction"] == "above"
                    else price <= float(alert["target_price"])
                )
                if not crossed:
                    continue
                # Deactivate before sending so a restart cannot duplicate a crossing.
                await alerts.mark_triggered(int(alert["id"]))
                try:
                    await bot.send_message(
                        chat_id=int(alert["chat_id"]),
                        text=(
                            f"🔔 PRICE ALERT TRIGGERED\n\n"
                            f"🪙 {alert['symbol']}\n"
                            f"🎯 Target: {float(alert['target_price']):g} USDT\n"
                            f"💵 Current: {price:g} USDT\n"
                            f"🔎 Source: {snapshot.source}"
                        ),
                    )
                except Exception:
                    logger.exception("Failed sending alert %s", alert["id"])
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Price alert watcher iteration failed")
        await asyncio.sleep(interval_seconds)
