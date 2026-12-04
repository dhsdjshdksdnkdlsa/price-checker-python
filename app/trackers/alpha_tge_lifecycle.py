import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from decimal import Decimal

from app.storage.campaigns import CampaignStore
from app.storage.deliveries import DeliveryStore
from app.trackers.alpha_tge import TGE
from app.trackers.rendering import render_tge_detected, render_tge_ended, render_tge_started

logger = logging.getLogger(__name__)
TRACKER = "alpha_tge"


def _decimal(value):
    return str(value) if value is not None else None


def _to_payload(tge: TGE) -> dict:
    return {
        "token": tge.token,
        "contract": tge.contract,
        "offering": _decimal(tge.offering),
        "target_bnb": _decimal(tge.target_bnb),
        "raised_bnb": _decimal(tge.raised_bnb),
        "user_cap_bnb": _decimal(tge.user_cap_bnb),
        "token_price_bnb": _decimal(tge.token_price_bnb),
        "bnb_usd": _decimal(tge.bnb_usd),
        "participants": tge.participants,
        "slots": tge.slots,
        "start_utc": tge.start_utc,
        "end_utc": tge.end_utc,
        "campaign_type": tge.campaign_type,
        "required_points": tge.required_points,
        "cost": _decimal(tge.cost),
    }


def _from_payload(payload: dict) -> TGE:
    return TGE(
        token=payload["token"],
        contract=payload["contract"],
        offering=Decimal(payload["offering"]) if payload.get("offering") is not None else None,
        target_bnb=Decimal(payload["target_bnb"])
        if payload.get("target_bnb") is not None
        else None,
        raised_bnb=Decimal(payload["raised_bnb"])
        if payload.get("raised_bnb") is not None
        else None,
        user_cap_bnb=Decimal(payload["user_cap_bnb"])
        if payload.get("user_cap_bnb") is not None
        else None,
        token_price_bnb=Decimal(payload["token_price_bnb"])
        if payload.get("token_price_bnb") is not None
        else None,
        bnb_usd=Decimal(payload["bnb_usd"]) if payload.get("bnb_usd") is not None else None,
        participants=payload.get("participants"),
        slots=payload.get("slots"),
        start_utc=payload.get("start_utc"),
        end_utc=payload.get("end_utc"),
        campaign_type=payload.get("campaign_type"),
        required_points=payload.get("required_points"),
        cost=Decimal(payload["cost"]) if payload.get("cost") is not None else None,
    )


def _verified(tge: TGE) -> bool:
    required = (
        tge.token,
        tge.contract,
        tge.offering,
        tge.target_bnb,
        tge.user_cap_bnb,
        tge.token_price_bnb,
        tge.bnb_usd,
        tge.participants,
        tge.start_utc,
        tge.end_utc,
        tge.campaign_type,
        tge.required_points,
    )
    if any(value is None or value == "" for value in required):
        return False
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", tge.contract):
        return False
    if tge.campaign_type.upper() not in {"FSFC", "OVERSUBSCRIBED"}:
        return False
    if any(
        value <= 0
        for value in (
            tge.offering,
            tge.target_bnb,
            tge.user_cap_bnb,
            tge.token_price_bnb,
            tge.bnb_usd,
        )
    ):
        return False
    if tge.required_points < 0 or tge.participants < 0:
        return False
    if tge.cost is not None and tge.cost < 0:
        return False
    try:
        start = datetime.fromisoformat(tge.start_utc.replace("Z", "+00:00"))
        end = datetime.fromisoformat(tge.end_utc.replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        if end <= start:
            return False
    except (TypeError, ValueError):
        return False
    if tge.campaign_type.upper() == "FSFC" and (tge.slots is None or tge.slots <= 0):
        return False
    if tge.campaign_type.upper() == "OVERSUBSCRIBED":
        if tge.raised_bnb is None or tge.oversub_multiple is None or tge.oversub_multiple <= 1:
            return False
    return True


class AlphaTgeLifecycle:
    def __init__(self, database, bot, market_service=None) -> None:
        self.database = database
        self.bot = bot
        self.market_service = market_service
        self.campaigns = CampaignStore(database)
        self.deliveries = DeliveryStore(database)

    async def initialize(self) -> None:
        await self.deliveries.initialize()

    async def ingest(self, campaign_id: str, tge: TGE, status: str, notify: bool = True) -> bool:
        if status not in {"upcoming", "active", "ended"}:
            raise ValueError("TGE status must be upcoming, active or ended")
        previous = await self.campaigns.get(TRACKER, campaign_id)
        payload = _to_payload(tge)
        verified = _verified(tge)
        if status == "ended" and notify and self.market_service is not None:
            try:
                bnb_snapshot = await self.market_service.spot("BNB")
                if bnb_snapshot is not None and bnb_snapshot.price is not None:
                    tge.bnb_usd = Decimal(str(bnb_snapshot.price))
                    payload = _to_payload(tge)
            except Exception:
                logger.exception("Could not refresh BNB/USD price for TGE end notification")
        await self.database.save_campaign(
            TRACKER, campaign_id, status if verified else "pending", verified, payload
        )
        if not verified:
            return False
        if not notify:
            return True

        previous_status = previous.get("status") if previous and previous.get("verified") else None
        if status == "upcoming":
            event_names = ["detected"]
        elif status == "active":
            event_names = ["detected", "started"]
        elif previous_status in {"upcoming", "active"}:
            event_names = ["detected", "started", "ended"]
        else:
            event_names = ["ended"]

        renderers = {
            "detected": render_tge_detected,
            "started": render_tge_started,
            "ended": render_tge_ended,
        }
        for event_name in event_names:
            message = renderers[event_name](tge)
            for chat_id in await self.database.get_subscribers():
                if await self.deliveries.get(TRACKER, campaign_id, chat_id, event_name):
                    continue
                try:
                    sent = await self.bot.send_message(chat_id=chat_id, text=message)
                    await self.deliveries.save(
                        TRACKER, campaign_id, chat_id, sent.message_id, event_name
                    )
                except Exception:
                    logger.exception("TGE %s notification failed for %s", event_name, campaign_id)
        return True

    async def refresh_onchain_progress(self) -> None:
        tge_address = "0x46c84f9493acb866a8465b0eb16ae2da1e404922"
        records = await self.campaigns.list_verified(TRACKER, ("active", "ended"))
        async with await self.database.connect() as db:
            cursor = await db.execute(
                """SELECT payload FROM chain_events
                   WHERE watched_address=? AND event_type='native_tx'""",
                (tge_address,),
            )
            event_rows = await cursor.fetchall()

        transactions = []
        for event in event_rows:
            try:
                transactions.append(json.loads(event["payload"]))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue

        for record in records:
            tge = _from_payload(record["payload"])
            try:
                start = datetime.fromisoformat(tge.start_utc.replace("Z", "+00:00"))
                end = datetime.fromisoformat(tge.end_utc.replace("Z", "+00:00"))
                if start.tzinfo is None:
                    start = start.replace(tzinfo=UTC)
                if end.tzinfo is None:
                    end = end.replace(tzinfo=UTC)
                start_ts, end_ts = int(start.timestamp()), int(end.timestamp())
            except (AttributeError, TypeError, ValueError):
                continue

            raised_onchain = Decimal("0")
            participants: set[str] = set()
            for transaction in transactions:
                if str(transaction.get("to", "")).lower() != tge_address:
                    continue
                if str(transaction.get("isError", "0")) != "0":
                    continue
                if str(transaction.get("txreceipt_status", "1")) == "0":
                    continue
                try:
                    timestamp = int(transaction.get("timeStamp", "0"))
                    value_wei = Decimal(str(transaction.get("value", "0")))
                except (TypeError, ValueError, ArithmeticError):
                    continue
                if not start_ts <= timestamp <= end_ts or value_wei <= 0:
                    continue
                raised_onchain += value_wei / Decimal(10**18)
                sender = str(transaction.get("from", "")).lower()
                if sender:
                    participants.add(sender)

            existing_raised = tge.raised_bnb or Decimal("0")
            existing_participants = tge.participants or 0
            merged_raised = max(existing_raised, raised_onchain)
            merged_participants = max(existing_participants, len(participants))
            if merged_raised == existing_raised and merged_participants == existing_participants:
                continue
            tge.raised_bnb = merged_raised
            tge.participants = merged_participants
            await self.ingest(record["campaign_id"], tge, record["status"], notify=False)

    async def refresh_time_status(self, now: datetime | None = None) -> None:
        current = now or datetime.now(UTC)
        records = await self.campaigns.list_verified(TRACKER, ("upcoming", "active"))
        for record in records:
            tge = _from_payload(record["payload"])
            try:
                start = datetime.fromisoformat(tge.start_utc.replace("Z", "+00:00"))
                end = datetime.fromisoformat(tge.end_utc.replace("Z", "+00:00"))
                if start.tzinfo is None:
                    start = start.replace(tzinfo=UTC)
                if end.tzinfo is None:
                    end = end.replace(tzinfo=UTC)
            except (AttributeError, TypeError, ValueError):
                continue
            next_status = (
                "ended" if current >= end else "active" if current >= start else "upcoming"
            )
            if next_status != record["status"]:
                await self.ingest(record["campaign_id"], tge, next_status, notify=True)

    async def run_time_status_loop(self, interval_seconds: int = 5) -> None:
        while True:
            try:
                await self.refresh_time_status()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Alpha TGE live time tracker failed")
            await asyncio.sleep(max(5, interval_seconds))

    async def run_onchain_progress_loop(self, interval_seconds: int = 15) -> None:
        while True:
            try:
                await self.refresh_onchain_progress()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Alpha TGE on-chain progress scan failed")
            await asyncio.sleep(max(5, interval_seconds))
