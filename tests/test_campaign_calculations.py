from datetime import datetime, timezone
from decimal import Decimal

from app.trackers.alpha_tge import TGE
from app.trackers.booster import RewardGroup
from app.trackers.calculations import countdown
from app.trackers.rendering import render_tge_live


def test_fsfc_tge_uses_fixed_token_price() -> None:
    tge = TGE(
        token="SAMPLE", contract="0xabc", token_price_bnb=Decimal("0.01"),
        campaign_type="FSFC",
    )
    allocation, cost, returned = tge.financials(Decimal("2"))
    assert allocation == Decimal("2") / Decimal("0.01")
    assert cost == Decimal("2")
    assert returned == Decimal("0")


def test_oversubscribed_tge_uses_pro_rata_offering() -> None:
    tge = TGE(
        token="SAMPLE", contract="0xabc", offering=Decimal("1000"),
        target_bnb=Decimal("10"), raised_bnb=Decimal("100"),
        token_price_bnb=Decimal("0.01"), campaign_type="Oversubscribed",
    )
    allocation, cost, returned = tge.financials(Decimal("10"))
    assert allocation == Decimal("100")
    assert cost == Decimal("1")
    assert returned == Decimal("9")


def test_random_winner_reward_uses_winner_count() -> None:
    group = RewardGroup(
        reward_pool=Decimal("500"), slots=100, winner_count=25, random_winners=True
    )
    assert group.reward_per_slot == Decimal("20")


def test_countdown_handles_expired_time() -> None:
    assert countdown(
        "2026-12-04T00:00:00Z",
        now=datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc),
    ) == "0h 0m 0s"


def test_tge_live_render_contains_time_left() -> None:
    tge = TGE(
        token="SAMPLE", contract="0xabc", offering=Decimal("1000"),
        target_bnb=Decimal("10"), raised_bnb=Decimal("5"),
        user_cap_bnb=Decimal("2"), token_price_bnb=Decimal("0.01"),
        campaign_type="FSFC", end_utc="2026-12-05T00:00:00Z",
    )
    assert "Time Left" in render_tge_live(tge)
