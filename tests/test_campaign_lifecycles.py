from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.storage.database import Database
from app.trackers.alpha_tge import TGE
from app.trackers.alpha_tge_lifecycle import AlphaTgeLifecycle
from app.trackers.booster import BoosterCampaign, RewardGroup
from app.trackers.booster_lifecycle import BoosterLifecycle
from app.trackers.rendering import render_tge_detected, render_tge_ended, render_tge_started


class FakeMarketService:
    async def spot(self, symbol):
        assert symbol == "BNB"
        return SimpleNamespace(price=777.0)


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
    lifecycle = AlphaTgeLifecycle(database, bot, FakeMarketService())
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
    assert "📋 TGE INFORMATION" in bot.sent[0]["text"]

    assert await lifecycle.ingest("tge-1", tge, "active")
    assert len(bot.sent) == 2
    assert "Binance Alpha TGE Started" in bot.sent[1]["text"]

    await lifecycle.ingest("tge-1", tge, "active")
    assert len(bot.sent) == 2

    assert await lifecycle.ingest("tge-1", tge, "ended")
    assert len(bot.sent) == 3
    assert "💹 BNB Price: $777" in bot.sent[2]["text"]

    tge.participants = None
    assert not await lifecycle.ingest("tge-missing-participants", tge, "active")
    assert len(bot.sent) == 3

    tge.participants = 10
    tge.cost = None
    tge.bnb_usd = None
    assert await lifecycle.ingest("tge-missing-optional-market-fields", tge, "upcoming")
    assert len(bot.sent) == 4
    assert "cost : \n" in bot.sent[3]["text"]
    assert "N/A" in bot.sent[3]["text"]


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


def test_tge_started_and_ended_use_locked_fields_and_section_heading() -> None:
    tge = TGE(
        token="EXAMPLE (EXM)",
        contract="0x" + "a" * 40,
        offering=Decimal("20000000"),
        target_bnb=Decimal("7794.13"),
        raised_bnb=Decimal("7794.13"),
        user_cap_bnb=Decimal("6"),
        token_price_bnb=Decimal("0.00038971"),
        bnb_usd=Decimal("748.5"),
        participants=50000,
        slots=100000,
        start_utc="2026-12-04T09:00:00Z",
        end_utc="2026-12-04T10:00:00Z",
        campaign_type="FSFC",
        required_points=200,
        cost=Decimal("1"),
    )
    started = render_tge_started(tge)
    assert started.startswith("🚀 Binance Alpha TGE Started")
    assert "💎 Total Tokens: 20M" in started
    assert "⚡️ Type: FSFC" in started
    assert "🎯 Required Points: 200" in started
    assert "🎟️ Slots: 100,000" in started
    assert "💰 Other DETAILS" in started
    assert "🎯 Target Raise: 7,794.13 BNB" in started
    assert "👤 User Cap: 6 BNB" in started
    assert "💰 Est. Price: 0.00038971 BNB (~$0.2917)" in started
    assert "👥 Total Participants: 50,000" in started
    assert started.index("💰 Est. Price:") < started.index("⚡️ Type:")
    assert "Contract:" not in started
    tge.cost = None
    detected = render_tge_detected(tge)
    assert "cost : \n" in detected
    assert "📋 TGE INFORMATION" in detected

    normal_ended = render_tge_ended(tge)
    assert "⚡️ Oversub: 0x" in normal_ended

    tge.raised_bnb = Decimal("13250.021")
    oversubscribed = render_tge_started(tge)
    assert "⚡️ Type: Oversubscribed" in oversubscribed
    assert "Oversub: 1.7x" in oversubscribed
    assert "Slots:" not in oversubscribed

    ended = render_tge_ended(tge)
    assert "🏁 BINANCE ALPHA TGE ENDED" in ended
    assert "👥 Final Participants: 50,000" in ended
    assert "💎 ALLOCATION CALCULATIONS" in ended
    assert "At Maximum Cap (6 BNB)" in ended
    assert "At 1 BNB (1 BNB)" in ended
    assert "🎁 Allocation:" in ended
    assert "💸 Cost:" in ended
    assert "🔄 Refund:" in ended
    assert "⚡️ Oversub: 1.7x" in ended
    assert "💹 BNB Price: $748.5" in ended
    assert "🏁 End Time:" in ended


@pytest.mark.asyncio
async def test_tge_time_tracker_moves_upcoming_campaign_to_active_and_ended(tmp_path) -> None:
    database = Database(str(tmp_path / "tge-time.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-2010, "supergroup", "TGE time group")
    bot = FakeBot()
    lifecycle = AlphaTgeLifecycle(database, bot)
    await lifecycle.initialize()
    start = datetime.now(UTC) + timedelta(hours=1)
    end = start + timedelta(hours=2)
    tge = TGE(
        token="TIME",
        contract="0x" + "b" * 40,
        offering=Decimal("100000"),
        target_bnb=Decimal("100"),
        raised_bnb=Decimal("0"),
        user_cap_bnb=Decimal("5"),
        token_price_bnb=Decimal("0.001"),
        bnb_usd=Decimal("600"),
        participants=10,
        slots=1000,
        start_utc=start.isoformat(),
        end_utc=end.isoformat(),
        campaign_type="FSFC",
        required_points=200,
        cost=Decimal("1"),
    )
    await lifecycle.ingest("tge-time-1", tge, "upcoming", notify=False)
    await lifecycle.refresh_time_status(now=start + timedelta(minutes=1))
    assert any("Binance Alpha TGE Started" in item["text"] for item in bot.sent)
    await lifecycle.refresh_time_status(now=end + timedelta(minutes=1))
    assert any("BINANCE ALPHA TGE ENDED" in item["text"] for item in bot.sent)
    assert await database.get_active_campaigns("alpha_tge") == []


@pytest.mark.asyncio
async def test_booster_time_tracker_starts_campaign_at_scheduled_time(tmp_path) -> None:
    database = Database(str(tmp_path / "booster-time.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-2011, "supergroup", "Booster time group")
    bot = FakeBot()
    lifecycle = BoosterLifecycle(database, bot)
    await lifecycle.initialize()
    start = datetime.now(UTC) + timedelta(hours=1)
    end = start + timedelta(hours=2)
    campaign = BoosterCampaign(
        name="Timed Booster",
        reward_pool="1000 USDC",
        alpha_points="100",
        cost="2",
        tasks=["Task 1: Complete activity"],
        reward_groups=[
            RewardGroup(
                task_names=["Task 1"],
                reward_pool=Decimal("1000"),
                slots=100,
                winner_count=100,
                reward_currency="USDC",
            )
        ],
        starts_utc=start.isoformat(),
        ends_utc=end.isoformat(),
        url="https://example.com/booster",
        usdc_usd=Decimal("1"),
    )
    await lifecycle.ingest("booster-time-1", campaign, "upcoming", notify=False)
    await lifecycle.refresh_time_status(now=start + timedelta(minutes=1))
    assert len(bot.sent) == 1
    assert "🌟 NEW BOOSTER CAMPAIGN" in bot.sent[0]["text"]
    await lifecycle.refresh_time_status(now=end + timedelta(minutes=1))
    assert await database.get_active_campaigns("booster") == []
