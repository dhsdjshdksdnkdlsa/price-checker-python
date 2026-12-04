import logging
from decimal import Decimal

from app.storage.campaigns import CampaignStore
from app.storage.deliveries import DeliveryStore
from app.trackers.booster import BoosterCampaign, RewardGroup
from app.trackers.rendering import render_booster_live_notification

logger = logging.getLogger(__name__)
TRACKER = "booster"


def _decimal(value):
    return str(value) if value is not None else None


def _to_payload(campaign: BoosterCampaign) -> dict:
    return {
        "name": campaign.name, "reward_pool_display": campaign.reward_pool,
        "alpha_points": campaign.alpha_points, "cost": campaign.cost,
        "tasks": campaign.tasks, "starts_utc": campaign.starts_utc,
        "ends_utc": campaign.ends_utc, "url": campaign.url,
        "usdc_usd": _decimal(campaign.usdc_usd),
        "reward_groups": [
            {
                "task_names": group.task_names,
                "reward_pool": _decimal(group.reward_pool),
                "slots": group.slots, "reward_currency": group.reward_currency,
                "winner_count": group.winner_count,
                "random_winners": group.random_winners,
            }
            for group in campaign.reward_groups
        ],
    }


def _verified(campaign: BoosterCampaign) -> bool:
    required = (
        campaign.name, campaign.reward_pool, campaign.alpha_points, campaign.cost,
        campaign.starts_utc, campaign.ends_utc, campaign.url,
    )
    if any(value is None or value == "" for value in required):
        return False
    if not campaign.tasks or not campaign.reward_groups:
        return False
    for group in campaign.reward_groups:
        winners = group.winner_count if group.winner_count is not None else group.slots
        if not group.task_names or group.reward_pool is None or winners is None or winners <= 0:
            return False
        if group.random_winners and group.winner_count is None:
            return False
        if group.reward_currency.upper() == "USDC" and campaign.usdc_usd is None:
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

    async def ingest(self, campaign_id: str, campaign: BoosterCampaign,
                     status: str = "active", notify: bool = True) -> bool:
        if status not in {"upcoming", "active", "ended"}:
            raise ValueError("Booster status must be upcoming, active or ended")
        previous = await self.campaigns.get(TRACKER, campaign_id)
        verified = _verified(campaign)
        payload = _to_payload(campaign)
        await self.database.save_campaign(
            TRACKER, campaign_id, status if verified else "pending", verified, payload
        )
        if not verified or status != "active":
            return False
        if not notify:
            return True
        if previous and previous.get("verified") and previous.get("status") == "active":
            return True

        campaign.live_verified = True
        message = render_booster_live_notification(campaign)
        for chat_id in await self.database.get_subscribers():
            if await self.deliveries.get(TRACKER, campaign_id, chat_id, "new_live"):
                continue
            try:
                sent = await self.bot.send_message(
                    chat_id=chat_id, text=message, parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                await self.deliveries.save(
                    TRACKER, campaign_id, chat_id, sent.message_id, "new_live"
                )
            except Exception:
                logger.exception("New Booster Live notification failed for %s", campaign_id)
        return True
