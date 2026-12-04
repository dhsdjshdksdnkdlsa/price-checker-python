import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.storage.deliveries import DeliveryStore
from app.storage.campaigns import CampaignStore
from app.trackers.alpha_airdrop import (
    AlphaAirdrop, render_completion, render_detection,
    render_points_reduced, render_reminder,
)

logger = logging.getLogger(__name__)
TRACKER = "alpha_airdrop"


def _parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except ValueError:
        return None


class AlphaAirdropLifecycle:
    def __init__(self, database, bot) -> None:
        self.database = database
        self.bot = bot
        self.deliveries = DeliveryStore(database)
        self.campaigns = CampaignStore(database)

    async def initialize(self) -> None:
        await self.deliveries.initialize()

    async def ingest(self, campaign_id: str, item: AlphaAirdrop,
                     status: str = "active", notify: bool = True) -> bool:
        ready = item.ready_for_announcement()
        previous_record = await self.campaigns.get(TRACKER, campaign_id)
        previous = (
            previous_record.get("payload")
            if previous_record and previous_record.get("verified") else None
        )
        payload = {
            "campaign_id": campaign_id,
            "token": item.token, "network": item.network,
            "required_points": item.required_points, "cost": item.cost,
            "campaign_type": item.campaign_type, "total_slots": item.total_slots,
            "start_utc": item.start_utc, "contract": item.contract,
            "claimed_percent": item.claimed_percent,
        }
        await self.database.save_campaign(
            TRACKER, campaign_id, status if ready else "pending", ready, payload
        )
        if not ready:
            return False

        if previous is None and notify:
            message = render_detection(item)
            for chat_id in await self.database.get_subscribers():
                delivery = await self.deliveries.get(TRACKER, campaign_id, chat_id, "detection")
                if delivery is not None:
                    continue
                try:
                    sent = await self.bot.send_message(chat_id=chat_id, text=message)
                    await self.deliveries.save(
                        TRACKER, campaign_id, chat_id, sent.message_id, "detection"
                    )
                except Exception:
                    logger.exception("Alpha airdrop detection send failed for %s", campaign_id)
        elif previous is not None and notify:
            try:
                old_points = int(previous.get("required_points"))
                new_points = int(item.required_points)
            except (TypeError, ValueError):
                old_points = new_points = 0
            if new_points and old_points and new_points < old_points:
                reduction = old_points - new_points
                notice = render_points_reduced(
                    item, reduction, new_points,
                    datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                )
                for chat_id in await self.database.get_subscribers():
                    key = f"alpha-points:{campaign_id}:{new_points}:{chat_id}"
                    async with await self.database.connect() as db:
                        cursor = await db.execute(
                            "SELECT 1 FROM notification_dedup WHERE dedup_key=?", (key,)
                        )
                        seen = await cursor.fetchone()
                    if seen:
                        continue
                    try:
                        await self.bot.send_message(chat_id=chat_id, text=notice)
                    except Exception:
                        logger.exception("Alpha points reduction send failed")
                        continue
                    async with await self.database.connect() as db:
                        await db.execute(
                            "INSERT OR IGNORE INTO notification_dedup(dedup_key) VALUES(?)",
                            (key,),
                        )
                        await db.commit()
        return True

    async def check_reminders(self, now: datetime | None = None) -> None:
        current = now or datetime.now(timezone.utc)
        for record in await self.campaigns.list_verified(TRACKER, ("upcoming", "active")):
            payload = record["payload"]
            payload["campaign_id"] = record["campaign_id"]
            item = AlphaAirdrop(**{
                key: payload.get(key) for key in (
                    "token", "network", "required_points", "cost", "campaign_type",
                    "total_slots", "start_utc", "contract", "claimed_percent",
                )
            })
            start = _parse_utc(item.start_utc)
            if start is None or not timedelta(0) <= start-current <= timedelta(minutes=5):
                continue
            for chat_id in await self.database.get_subscribers():
                delivery = await self.deliveries.get(
                    TRACKER, payload["campaign_id"], chat_id, "reminder"
                )
                if delivery is not None:
                    continue
                try:
                    sent = await self.bot.send_message(
                        chat_id=chat_id, text=render_reminder(item)
                    )
                    await self.deliveries.save(
                        TRACKER, payload["campaign_id"], chat_id, sent.message_id,
                        "reminder", item.claimed_percent or 0,
                    )
                except Exception:
                    logger.exception("Alpha airdrop reminder send failed")

    async def update_claimed_percent(self, campaign_id: str, percent: float) -> None:
        if not 0 <= percent <= 100:
            raise ValueError("Claimed percentage must be between 0 and 100")
        rows = await self.database.get_active_campaigns(TRACKER)
        payload = next((row for row in rows if row.get("campaign_id") == campaign_id), None)
        if payload is None:
            return
        item = AlphaAirdrop(**{
            key: payload.get(key) for key in (
                "token", "network", "required_points", "cost", "campaign_type",
                "total_slots", "start_utc", "contract",
            )
        }, claimed_percent=percent)
        completed = percent >= 100
        payload["claimed_percent"] = percent
        await self.database.save_campaign(
            TRACKER, campaign_id, "ended" if completed else "active", True, payload
        )
        message = render_completion(item) if completed else render_reminder(item)
        for chat_id in await self.database.get_subscribers():
            delivery = await self.deliveries.get(
                TRACKER, campaign_id, chat_id, "reminder"
            )
            if delivery is None or delivery.get("completed"):
                continue
            if delivery.get("last_percent") is not None and percent == delivery["last_percent"]:
                continue
            try:
                await self.bot.edit_message_text(
                    chat_id=chat_id, message_id=delivery["message_id"], text=message
                )
                await self.deliveries.update_progress(
                    TRACKER, campaign_id, chat_id, "reminder", percent, completed
                )
            except Exception:
                logger.exception("Alpha claim progress edit failed for %s", campaign_id)

    async def run_reminder_loop(self, interval_seconds: int = 15) -> None:
        while True:
            try:
                await self.check_reminders()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Alpha airdrop reminder loop failed")
            await asyncio.sleep(max(5, interval_seconds))
