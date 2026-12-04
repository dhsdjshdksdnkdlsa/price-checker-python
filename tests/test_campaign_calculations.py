from datetime import UTC, datetime
from decimal import Decimal

from app.trackers.alpha_tge import TGE
from app.trackers.booster import BoosterCampaign, RewardGroup
from app.trackers.calculations import countdown
from app.trackers.rendering import render_booster_campaign, render_tge_live


def test_fsfc_tge_uses_fixed_token_price() -> None:
    tge = TGE(
        token="SAMPLE",
        contract="0xabc",
        token_price_bnb=Decimal("0.01"),
        campaign_type="FSFC",
    )
    allocation, cost, returned = tge.financials(Decimal("2"))
    assert allocation == Decimal("2") / Decimal("0.01")
    assert cost == Decimal("2")
    assert returned == Decimal("0")


def test_oversubscribed_tge_uses_pro_rata_offering() -> None:
    tge = TGE(
        token="SAMPLE",
        contract="0xabc",
        offering=Decimal("1000"),
        target_bnb=Decimal("10"),
        raised_bnb=Decimal("100"),
        token_price_bnb=Decimal("0.01"),
        campaign_type="Oversubscribed",
    )
    allocation, cost, returned = tge.financials(Decimal("10"))
    assert allocation == Decimal("100")
    assert cost == Decimal("1")
    assert returned == Decimal("9")


def test_random_winner_reward_uses_winner_count() -> None:
    group = RewardGroup(reward_pool=Decimal("500"), slots=100, winner_count=25, random_winners=True)
    assert group.reward_per_slot == Decimal("20")


def test_countdown_handles_expired_time() -> None:
    assert (
        countdown(
            "2026-12-04T00:00:00Z",
            now=datetime(2026, 12, 4, 1, 0, tzinfo=UTC),
        )
        == "0h 0m 0s"
    )


def test_tge_live_render_contains_time_left() -> None:
    tge = TGE(
        token="SAMPLE",
        contract="0xabc",
        offering=Decimal("1000"),
        target_bnb=Decimal("10"),
        raised_bnb=Decimal("5"),
        user_cap_bnb=Decimal("2"),
        token_price_bnb=Decimal("0.01"),
        campaign_type="FSFC",
        end_utc="2026-12-05T00:00:00Z",
    )
    assert "Time Left" in render_tge_live(tge)


def test_booster_render_uses_verified_usdc_usd_rate() -> None:
    campaign = BoosterCampaign(
        name="Test",
        reward_groups=[
            RewardGroup(
                task_names=["Task 1"], reward_pool=Decimal("100"), slots=10, winner_count=10
            )
        ],
        ends_utc="2026-12-05T00:00:00Z",
        live_verified=True,
        usdc_usd=Decimal("0.999"),
    )
    rendered = render_booster_campaign(campaign)
    assert "10 USDC (~$9.99)" in rendered
    assert "Time Left" in rendered


def test_tge_uses_live_oversubscription_even_if_source_type_says_fsfc() -> None:
    tge = TGE(
        token="SAMPLE",
        contract="0xabc",
        offering=Decimal("1000"),
        target_bnb=Decimal("10"),
        raised_bnb=Decimal("100"),
        token_price_bnb=Decimal("0.01"),
        campaign_type="FSFC",
    )
    allocation, cost, returned = tge.financials(Decimal("10"))
    assert allocation == Decimal("100")
    assert cost == Decimal("1")
    assert returned == Decimal("9")


def test_random_winner_reward_is_not_guessed_without_winner_count() -> None:
    group = RewardGroup(reward_pool=Decimal("500"), slots=100, random_winners=True)
    assert group.reward_per_slot is None


def test_tge_started_render_uses_formatted_utc_and_token_offering() -> None:
    from app.trackers.rendering import render_tge_started

    tge = TGE(
        token="EXM",
        contract="0xabc",
        offering=Decimal("20000000"),
        target_bnb=Decimal("100"),
        raised_bnb=Decimal("0"),
        user_cap_bnb=Decimal("5"),
        token_price_bnb=Decimal("0.01"),
        bnb_usd=Decimal("600"),
        participants=10,
        slots=1000,
        start_utc="2026-12-04T05:00:00+00:00",
        end_utc="2026-12-04T09:00:00+00:00",
        campaign_type="FSFC",
        required_points=200,
        cost=Decimal("1"),
    )
    rendered = render_tge_started(tge)
    assert "Offering: 20,000,000 EXM" in rendered
    assert "Start: 04 Dec 2026 · 05:00 UTC" in rendered
    assert "End: 04 Dec 2026 · 09:00 UTC" in rendered


def test_lucky_draw_notification_uses_random_winner_calculation() -> None:
    from decimal import Decimal

    from app.trackers.booster import BoosterCampaign, RewardGroup
    from app.trackers.rendering import render_booster_campaign_notification

    campaign = BoosterCampaign(
        name="Lucky Booster",
        reward_pool="1000 USDC",
        alpha_points="10",
        cost="1",
        tasks=["Task 1: Join the community"],
        reward_groups=[
            RewardGroup(
                task_names=["Task 1"],
                reward_pool=Decimal("1000"),
                reward_currency="USDC",
                winner_count=50,
                random_winners=True,
            )
        ],
        starts_utc="2026-12-04T10:00:00Z",
        ends_utc="2026-12-04T12:00:00Z",
        url="https://example.com/booster",
        live_verified=True,
        usdc_usd=Decimal("1"),
    )
    message = render_booster_campaign_notification(campaign)
    assert "🎲 LUCKY DRAW" in message
    assert "👥 Winners: 50 random users" in message
    assert "Estimated Reward: 20 USDC (~$20)" in message
    assert "Allocation ÷ winners = reward per winner" in message
