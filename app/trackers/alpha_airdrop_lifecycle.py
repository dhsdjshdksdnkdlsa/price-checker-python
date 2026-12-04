import asyncio
import json
import logging
import re
from datetime import UTC, datetime, timedelta

from telegram import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

from app.storage.campaigns import CampaignStore
from app.storage.deliveries import DeliveryStore
from app.trackers.alpha_airdrop import (
    AlphaAirdrop,
    render_completion,
    render_detection,
    render_points_reduced,
    render_postponed,
    render_postponed_time_update,
    render_reminder,
    render_token_detected,
)

logger = logging.getLogger(__name__)
TRACKER = "alpha_airdrop"
ALPHA_AIRDROP_ADDRESS = "0x73D8bD54F7Cf5FAb43fE4Ef40A62D390644946Db".lower()


def _parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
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

    async def notify_token_contract(self, contract: str, token: str, network: str = "BSC") -> bool:
        if not re.fullmatch(r"0x[a-fA-F0-9]{40}", str(contract or "")):
            return False
        item = AlphaAirdrop(token=token or "N/A", network=network, contract=contract)
        message = render_token_detected(item)
        if message is None:
            return False
        campaign_id = f"contract:{contract.lower()}"
        markup = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        text="📋 Copy Contract",
                        copy_text=CopyTextButton(text=contract),
                    )
                ]
            ]
        )
        for chat_id in await self.database.get_subscribers():
            if await self.deliveries.get(TRACKER, campaign_id, chat_id, "token_detected"):
                continue
            try:
                sent = await self.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode="HTML",
                    reply_markup=markup,
                )
                await self.deliveries.save(
                    TRACKER, campaign_id, chat_id, sent.message_id, "token_detected"
                )
            except Exception:
                logger.exception("Alpha token contract notification failed for %s", contract)
        return True

    async def ingest(
        self, campaign_id: str, item: AlphaAirdrop, status: str = "active", notify: bool = True
    ) -> bool:
        ready = item.ready_for_announcement()
        previous_record = await self.campaigns.get(TRACKER, campaign_id)
        previous = previous_record.get("payload") if previous_record else None
        previous_status = previous_record.get("status") if previous_record else None
        postponed_update_already_sent = bool(previous and previous.get("postponed_time_notified"))
        payload = {
            "campaign_id": campaign_id,
            "token": item.token,
            "network": item.network,
            "required_points": item.required_points,
            "cost": item.cost,
            "campaign_type": item.campaign_type,
            "total_slots": item.total_slots,
            "start_utc": item.start_utc,
            "contract": item.contract,
            "claimed_percent": item.claimed_percent,
            "end_utc": item.end_utc,
            "postponed": item.postponed,
        }
        if postponed_update_already_sent:
            payload["postponed_time_notified"] = True
        if item.postponed:
            await self.database.save_campaign(TRACKER, campaign_id, "postponed", False, payload)
            valid_contract = bool(
                item.contract and re.fullmatch(r"0x[a-fA-F0-9]{40}", item.contract)
            )
            if not all((item.token, item.network)) or not valid_contract:
                return True
            if notify:
                message = render_postponed(item)
                for chat_id in await self.database.get_subscribers():
                    if await self.deliveries.get(TRACKER, campaign_id, chat_id, "postponed"):
                        continue
                    try:
                        sent = await self.bot.send_message(chat_id=chat_id, text=message)
                        await self.deliveries.save(
                            TRACKER, campaign_id, chat_id, sent.message_id, "postponed"
                        )
                    except Exception:
                        logger.exception("Alpha airdrop postponed notice failed")
            return True

        if previous_status == "postponed" and ready and not notify:
            await self.database.save_campaign(TRACKER, campaign_id, "postponed", False, payload)
            return True

        await self.database.save_campaign(
            TRACKER, campaign_id, status if ready else "pending", ready, payload
        )
        if not ready:
            return False

        if previous_status == "postponed":
            payload["postponed_time_notified"] = True
            await self.database.save_campaign(TRACKER, campaign_id, status, True, payload)
            message = render_postponed_time_update(item)
            for chat_id in await self.database.get_subscribers():
                if await self.deliveries.get(TRACKER, campaign_id, chat_id, "postponed_time"):
                    continue
                try:
                    sent = await self.bot.send_message(chat_id=chat_id, text=message)
                    await self.deliveries.save(
                        TRACKER, campaign_id, chat_id, sent.message_id, "postponed_time"
                    )
                except Exception:
                    logger.exception("Alpha postponed start-time update failed")
            return True

        if notify and not postponed_update_already_sent:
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

        if notify and not postponed_update_already_sent:
            contract_message = render_token_detected(item)
            if contract_message is not None:
                await self.notify_token_contract(
                    item.contract, item.token or "N/A", item.network or "BSC"
                )

        if previous is not None and notify:
            try:
                old_points = int(previous.get("required_points"))
                new_points = int(item.required_points)
            except (TypeError, ValueError):
                old_points = new_points = 0
            if new_points and old_points and new_points < old_points:
                reduction = old_points - new_points
                notice = render_points_reduced(
                    item,
                    reduction,
                    new_points,
                    datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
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
        current = now or datetime.now(UTC)
        for record in await self.campaigns.list_verified(TRACKER, ("upcoming", "active")):
            payload = record["payload"]
            payload["campaign_id"] = record["campaign_id"]
            item = AlphaAirdrop(
                **{
                    key: payload.get(key)
                    for key in (
                        "token",
                        "network",
                        "required_points",
                        "cost",
                        "campaign_type",
                        "total_slots",
                        "start_utc",
                        "contract",
                        "claimed_percent",
                        "end_utc",
                    )
                }
            )
            start = _parse_utc(item.start_utc)
            if start is None or not timedelta(
                minutes=4, seconds=30
            ) <= start - current <= timedelta(minutes=5):
                continue
            for chat_id in await self.database.get_subscribers():
                delivery = await self.deliveries.get(
                    TRACKER, payload["campaign_id"], chat_id, "reminder"
                )
                if delivery is not None:
                    continue
                try:
                    sent = await self.bot.send_message(chat_id=chat_id, text=render_reminder(item))
                    await self.deliveries.save(
                        TRACKER,
                        payload["campaign_id"],
                        chat_id,
                        sent.message_id,
                        "reminder",
                        item.claimed_percent or 0,
                    )
                except Exception:
                    logger.exception("Alpha airdrop reminder send failed")

    async def update_claimed_percent(self, campaign_id: str, percent: float) -> None:
        if not 0 <= percent <= 100:
            raise ValueError("Claimed percentage must be between 0 and 100")
        record = await self.campaigns.get(TRACKER, campaign_id)
        if record is None or not record.get("verified"):
            return
        payload = record["payload"]
        previous_percent = payload.get("claimed_percent")
        if previous_percent is not None:
            try:
                old_value = float(previous_percent)
                if percent < old_value or (percent == old_value and percent < 100):
                    return
            except (TypeError, ValueError):
                pass
        item = AlphaAirdrop(
            **{
                key: payload.get(key)
                for key in (
                    "token",
                    "network",
                    "required_points",
                    "cost",
                    "campaign_type",
                    "total_slots",
                    "start_utc",
                    "contract",
                    "end_utc",
                )
            },
            claimed_percent=percent,
        )
        completed = percent >= 100
        payload["claimed_percent"] = percent
        await self.database.save_campaign(TRACKER, campaign_id, "active", True, payload)
        message = render_completion(item) if completed else render_reminder(item)
        delivery_failed = False
        for chat_id in await self.database.get_subscribers():
            delivery = await self.deliveries.get(TRACKER, campaign_id, chat_id, "reminder")
            if delivery is None:
                completion_delivery = await self.deliveries.get(
                    TRACKER, campaign_id, chat_id, "completion"
                )
                if completed and completion_delivery is None:
                    try:
                        sent = await self.bot.send_message(
                            chat_id=chat_id, text=render_completion(item)
                        )
                        await self.deliveries.save(
                            TRACKER,
                            campaign_id,
                            chat_id,
                            sent.message_id,
                            "completion",
                            percent,
                            True,
                        )
                    except Exception:
                        delivery_failed = True
                        logger.exception("Alpha airdrop completion send failed")
                continue
            if delivery.get("completed"):
                continue
            if (
                not completed
                and delivery.get("last_percent") is not None
                and percent == delivery["last_percent"]
            ):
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
                if (
                    completed
                    and await self.deliveries.get(TRACKER, campaign_id, chat_id, "completion")
                    is None
                ):
                    try:
                        sent = await self.bot.send_message(
                            chat_id=chat_id, text=render_completion(item)
                        )
                        await self.deliveries.save(
                            TRACKER,
                            campaign_id,
                            chat_id,
                            sent.message_id,
                            "completion",
                            percent,
                            True,
                        )
                    except Exception:
                        delivery_failed = True
                        logger.exception("Alpha airdrop completion fallback failed")
        if completed and not delivery_failed:
            await self.database.save_campaign(TRACKER, campaign_id, "ended", True, payload)

    async def refresh_claim_progress(self) -> None:
        records = await self.campaigns.list_verified(TRACKER, ("active",))
        async with await self.database.connect() as db:
            cursor = await db.execute(
                """SELECT payload FROM chain_events
                   WHERE watched_address=? AND event_type LIKE 'token_transfer%'""",
                (ALPHA_AIRDROP_ADDRESS,),
            )
            event_rows = await cursor.fetchall()
        transfers = []
        for event in event_rows:
            try:
                transfers.append(json.loads(event["payload"]))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue

        for record in records:
            payload = record["payload"]
            contract = str(payload.get("contract") or "").lower()
            start = _parse_utc(payload.get("start_utc"))
            try:
                slots = int(str(payload.get("total_slots")).replace(",", ""))
            except (TypeError, ValueError):
                continue
            if not contract or start is None or slots <= 0:
                continue
            start_timestamp = int(start.timestamp())
            recipients: set[str] = set()
            for transfer in transfers:
                if str(transfer.get("contractAddress", "")).lower() != contract:
                    continue
                if str(transfer.get("from", "")).lower() != ALPHA_AIRDROP_ADDRESS:
                    continue
                recipient = str(transfer.get("to", "")).lower()
                try:
                    timestamp = int(transfer.get("timeStamp", "0"))
                except (TypeError, ValueError):
                    continue
                if recipient and timestamp >= start_timestamp:
                    recipients.add(recipient)
            percent = min(100.0, len(recipients) / slots * 100)
            await self.update_claimed_percent(record["campaign_id"], percent)

    async def refresh_time_status(self, now: datetime | None = None) -> None:
        current = now or datetime.now(UTC)
        for record in await self.campaigns.list_verified(TRACKER, ("upcoming",)):
            payload = record["payload"]
            start = _parse_utc(payload.get("start_utc"))
            if start is None or current < start:
                continue
            item = AlphaAirdrop(
                **{
                    key: payload.get(key)
                    for key in (
                        "token",
                        "network",
                        "required_points",
                        "cost",
                        "campaign_type",
                        "total_slots",
                        "start_utc",
                        "contract",
                        "claimed_percent",
                        "end_utc",
                    )
                }
            )
            await self.ingest(record["campaign_id"], item, status="active", notify=True)

    async def run_claim_progress_loop(self, interval_seconds: int = 15) -> None:
        while True:
            try:
                await self.refresh_claim_progress()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Alpha aggregate claim progress scan failed")
            await asyncio.sleep(max(5, interval_seconds))

    async def run_reminder_loop(self, interval_seconds: int = 15) -> None:
        while True:
            try:
                await self.refresh_time_status()
                await self.check_reminders()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Alpha airdrop reminder loop failed")
            await asyncio.sleep(max(5, interval_seconds))
