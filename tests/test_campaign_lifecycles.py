from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.storage.database import Database
from app.trackers.alpha_tge import TGE
from app.trackers.alpha_tge_lifecycle import AlphaTgeLifecycle
from app.trackers.booster import BoosterCampaign, RewardGroup
from app.trackers.booster_lifecycle import BoosterLifecycle


class FakeBot:
    def __init__(self) -> None:
        self.sent = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(message_id=len(self.sent))


@pytest.mark.asyncio
async def test_tge_lifecycle_sends_detected_then_started_once(tmp_path) -> None:
    database = Database(str(tmp_path / "tge.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-2001, "supergroup", "TGE group")
    bot = FakeBot()
    lifecycle = AlphaTgeLifecycle(database, bot)
    await lifecycle.initialize()
    tge = TGE(
        token="SAMPLE",
        contract="0x" + "a" * 40,
        offering=Decimal("100000"),
        target_bnb=Decimal("100"),
        raised_bnb=Decimal("0"),
        user_cap_bnb=Decimal("5"),
        token_price_bnb=Decimal("0.001"),
        bnb_usd=Decimal("600"),
        participants=10,
        slots=1000,
        start_utc="2026-12-04T10:00:00Z",
        end_utc="2026-12-04T12:00:00Z",
        campaign_type="FSFC",
        required_points=200,
        cost=Decimal("1"),
    )
    assert await lifecycle.ingest("tge-1", tge, "upcoming")
    assert len(bot.sent) == 1
    assert "TGE DETECTED" in bot.sent[0]["text"]

    assert await lifecycle.ingest("tge-1", tge, "active")
    assert len(bot.sent) == 2
    assert "TGE STARTED" in bot.sent[1]["text"]

    await lifecycle.ingest("tge-1", tge, "active")
    assert len(bot.sent) == 2


@pytest.mark.asyncio
async def test_booster_lifecycle_sends_locked_campaign_notice_once(tmp_path) -> None:
    database = Database(str(tmp_path / "booster.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-2002, "supergroup", "Booster group")
    bot = FakeBot()
    lifecycle = BoosterLifecycle(database, bot)
    await lifecycle.initialize()
    campaign = BoosterCampaign(
        name="Sample Booster",
        reward_pool="1000 USDC",
        alpha_points="100",
        cost="2",
        tasks=["Task 1: Follow project on X"],
        reward_groups=[
            RewardGroup(
                task_names=["Task 1"],
                reward_pool=Decimal("1000"),
                slots=100,
                winner_count=100,
                reward_currency="USDC",
                tier_label="Tier 1",
                eligibility="Complete all tasks",
            )
        ],
        starts_utc="2026-12-04T10:00:00Z",
        ends_utc="2026-12-04T12:00:00Z",
        url="https://example.com/booster",
        usdc_usd=Decimal("1"),
    )
    assert await lifecycle.ingest("booster-1", campaign, "upcoming")
    assert bot.sent == []
    assert await lifecycle.ingest("booster-1", campaign, "active")
    assert len(bot.sent) == 1
    assert "🌟 NEW BOOSTER CAMPAIGN" in bot.sent[0]["text"]
    assert "💵 Deduct: 2" in bot.sent[0]["text"]
    assert "🏆 BOOSTER REWARD" in bot.sent[0]["text"]
    assert "Tier 1" in bot.sent[0]["text"]
    assert "🎟️ Total Quota: 100" in bot.sent[0]["text"]
    assert "Reward: 10 USDC (~$10)" in bot.sent[0]["text"]
    assert "Allocation ÷ quota = reward per slot" in bot.sent[0]["text"]
    assert "Complete all tasks" in bot.sent[0]["text"]
    assert "BOOSTER LIVE" not in bot.sent[0]["text"]
    assert "⏰ Starts:" in bot.sent[0]["text"]
    assert "⏳ Ends:" in bot.sent[0]["text"]
    message = bot.sent[0]["text"]
    assert '<a href="https://example.com/booster">Open Booster</a>' in message
    assert "Total Allocation: 1,000 USDC" in message
    assert "Remaining Quota: 0" in message
    assert message.index("⏳ Ends:") < message.index(
        '<a href="https://example.com/booster">Open Booster</a>'
    )

    await lifecycle.ingest("booster-1", campaign, "active")
    assert len(bot.sent) == 1
