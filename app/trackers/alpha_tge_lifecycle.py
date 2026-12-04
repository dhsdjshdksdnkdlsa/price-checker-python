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
        tge.start_utc,
        tge.end_utc,
        tge.campaign_type,
        tge.required_points,
        tge.cost,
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
    if tge.required_points < 0 or tge.cost < 0:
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
    def __init__(self, database, bot) -> None:
        self.database = database
        self.bot = bot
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
