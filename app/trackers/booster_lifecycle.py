import asyncio
import logging
import re
from datetime import UTC, datetime
from decimal import Decimal

from app.storage.campaigns import CampaignStore
from app.storage.deliveries import DeliveryStore
from app.trackers.booster import BoosterCampaign, RewardGroup
from app.trackers.rendering import render_booster_campaign_notification

logger = logging.getLogger(__name__)
TRACKER = "booster"


def _decimal(value):
    return str(value) if value is not None else None


def _to_payload(campaign: BoosterCampaign) -> dict:
    return {
        "name": campaign.name,
        "reward_pool_display": campaign.reward_pool,
        "alpha_points": campaign.alpha_points,
        "cost": campaign.cost,
        "tasks": campaign.tasks,
        "starts_utc": campaign.starts_utc,
        "ends_utc": campaign.ends_utc,
        "url": campaign.url,
        "usdc_usd": _decimal(campaign.usdc_usd),
        "reward_groups": [
            {
                "task_names": group.task_names,
                "reward_pool": _decimal(group.reward_pool),
                "slots": group.slots,
                "reward_currency": group.reward_currency,
                "winner_count": group.winner_count,
                "random_winners": group.random_winners,
                "tier_label": group.tier_label,
                "eligibility": group.eligibility,
            }
            for group in campaign.reward_groups
        ],
    }


def _verified(campaign: BoosterCampaign) -> bool:
    required = (
        campaign.name,
        campaign.reward_pool,
        campaign.alpha_points,
        campaign.cost,
        campaign.starts_utc,
        campaign.ends_utc,
        campaign.url,
    )
    if any(
        value is None or str(value).strip().upper() in {"", "N/A", "TBA", "UNKNOWN"}
        for value in required
    ):
        return False
    if not campaign.url.startswith(("https://", "http://")):
        return False
    try:
        total_pool = Decimal(re.sub(r"[^0-9.]", "", campaign.reward_pool))
        points = Decimal(re.sub(r"[^0-9.]", "", campaign.alpha_points))
        cost = Decimal(re.sub(r"[^0-9.]", "", campaign.cost))
        start = datetime.fromisoformat(campaign.starts_utc.replace("Z", "+00:00"))
        end = datetime.fromisoformat(campaign.ends_utc.replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        if total_pool <= 0 or points < 0 or cost < 0 or end <= start:
            return False
    except (ValueError, TypeError, ArithmeticError):
        return False
    if not campaign.tasks or not campaign.reward_groups:
        return False
    for group in campaign.reward_groups:
        winners = group.winner_count if group.random_winners else group.slots
        if (
            not group.task_names
            or group.reward_pool is None
            or group.reward_pool <= 0
            or winners is None
            or winners <= 0
        ):
            return False
        if group.slots is not None and group.slots <= 0:
            return False
        if group.random_winners and group.winner_count is None:
            return False
        if group.reward_currency.upper() == "USDC":
            if campaign.usdc_usd is None or campaign.usdc_usd <= 0:
                return False
    return True


class BoosterLifecycle:
    def __init__(self, database, bot) -> None:
        self.database = database
        self.bot = bot
        self.campaigns = CampaignStore(database)
        self.deliveries = DeliveryStore(database)

    async def initialize(self) -> None:
        await self.deliveries.initialize()

    async def refresh_time_status(self, now: datetime | None = None) -> None:
        current = now or datetime.now(UTC)
        records = await self.campaigns.list_verified(TRACKER, ("upcoming", "active"))
        for record in records:
            payload = record["payload"]
            try:
                start = datetime.fromisoformat(payload["starts_utc"].replace("Z", "+00:00"))
                end = datetime.fromisoformat(payload["ends_utc"].replace("Z", "+00:00"))
                if start.tzinfo is None:
                    start = start.replace(tzinfo=UTC)
                if end.tzinfo is None:
                    end = end.replace(tzinfo=UTC)
            except (KeyError, TypeError, ValueError):
                continue
            next_status = (
                "ended" if current >= end else "active" if current >= start else "upcoming"
            )
            if next_status == record["status"]:
                continue
            groups = [
                RewardGroup(
                    task_names=group.get("task_names", []),
                    reward_pool=Decimal(group["reward_pool"])
                    if group.get("reward_pool") is not None
                    else None,
                    slots=group.get("slots"),
                    reward_currency=group.get("reward_currency", "USDC"),
                    winner_count=group.get("winner_count"),
                    random_winners=bool(group.get("random_winners", False)),
                    tier_label=group.get("tier_label"),
                    eligibility=group.get("eligibility"),
                )
                for group in payload.get("reward_groups", [])
            ]
            campaign = BoosterCampaign(
                name=payload.get("name", "N/A"),
                reward_pool=payload.get("reward_pool_display"),
                alpha_points=payload.get("alpha_points"),
                cost=payload.get("cost"),
                tasks=payload.get("tasks", []),
                reward_groups=groups,
                starts_utc=payload.get("starts_utc"),
                ends_utc=payload.get("ends_utc"),
                url=payload.get("url"),
                live_verified=True,
                usdc_usd=Decimal(payload["usdc_usd"])
                if payload.get("usdc_usd") is not None
                else None,
            )
            await self.ingest(record["campaign_id"], campaign, next_status, notify=True)

    async def run_time_status_loop(self, interval_seconds: int = 5) -> None:
        while True:
            try:
                await self.refresh_time_status()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Binance Booster live time tracker failed")
            await asyncio.sleep(max(5, interval_seconds))

    async def ingest(
        self, campaign_id: str, campaign: BoosterCampaign, status: str, notify: bool = True
    ) -> bool:
        if status not in {"upcoming", "active", "ended"}:
            raise ValueError("Booster status must be upcoming, active or ended")
        verified = _verified(campaign)
        payload = _to_payload(campaign)
        await self.database.save_campaign(
            TRACKER, campaign_id, status if verified else "pending", verified, payload
        )
        if not verified:
            return False
        if status != "active" or not notify:
            return True

        campaign.live_verified = True
        message = render_booster_campaign_notification(campaign)
        for chat_id in await self.database.get_subscribers():
            if await self.deliveries.get(TRACKER, campaign_id, chat_id, "new_campaign"):
                continue
            try:
                sent = await self.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                await self.deliveries.save(
                    TRACKER, campaign_id, chat_id, sent.message_id, "new_campaign"
                )
            except Exception:
                logger.exception("New Booster Campaign notification failed for %s", campaign_id)
        return True
