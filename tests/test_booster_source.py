from decimal import Decimal

from app.trackers.binance_booster_source import parse_booster_article


def test_booster_article_parses_task_groups_and_reward_per_slot() -> None:
    html = """
    <html><body>
      <p>Name: Sample Booster</p>
      <p>Total Reward Pool: 100,000 USDC</p>
      <p>Alpha Points: 2</p>
      <p>Cost: 2</p>
      <p>Task 1: Follow @sample on X</p>
      <p>Task 2: Buy token worth $100</p>
      <h3>Reward details (Tasks 1–2)</h3>
      <p>Reward Pool: 50,000 USDC</p>
      <p>Slots: 10,000</p>
      <p>Starts: 04 Dec 2026 · 09:00 UTC</p>
      <p>Ends: 04 Dec 2026 · 12:00 UTC</p>
    </body></html>
    """
    campaign = parse_booster_article(
        "New Booster Campaign",
        html,
        "https://example.com/booster",
        Decimal("0.999"),
    )
    assert campaign is not None
    assert campaign.name == "Sample Booster"
    assert len(campaign.tasks) == 2
    assert campaign.reward_groups[0].reward_per_slot == Decimal("5")
    assert campaign.usdc_usd == Decimal("0.999")


def test_random_winner_group_extracts_winner_count() -> None:
    html = """
    <p>Name: Random Booster</p>
    <p>Total Reward Pool: 10,000 USDC</p>
    <p>Alpha Points: 10</p>
    <p>Cost: 1</p>
    <p>Task 1: Repost</p>
    <h3>Reward details (Task 1)</h3>
    <p>Reward: 20 USDC</p>
    <p>Slots: 1,000</p>
    <p>Random Winners: 500</p>
    <p>Starts: 04 Dec 2026 · 09:00 UTC</p>
    <p>Ends: 04 Dec 2026 · 12:00 UTC</p>
    """
    campaign = parse_booster_article(
        "Booster campaign", html, "https://example.com/booster", Decimal("1")
    )
    assert campaign is not None
    group = campaign.reward_groups[0]
    assert group.winner_count == 500
    assert group.random_winners is True
    assert group.reward_per_slot == Decimal("20")


def test_new_campaign_parser_supports_deduct_tiers_and_lucky_draws() -> None:
    html = """
    <html><body>
      <p>Name: Tiered Booster</p>
      <p>Total Reward Pool: 20,000 USDC</p>
      <p>Alpha Points: 20</p>
      <p>Deduct: 3 USDC</p>
      <p>Mandatory Task 1: Follow the project</p>
      <p>Optional Task 2: Join the community</p>
      <h3>🏆 BOOSTER REWARD (Tasks 1–2)</h3>
      <p>Tier: Bronze</p>
      <p>Eligibility: Complete both tasks</p>
      <p>Reward Pool: 10,000 USDC</p>
      <p>Total Quota: 1,000</p>
      <h3>🎲 LUCKY DRAW (Task 2)</h3>
      <p>Winners: 100 random users</p>
      <p>Reward: 100 USDC</p>
      <p>Starts: 04 Dec 2026 · 09:00 UTC</p>
      <p>Ends: 04 Dec 2026 · 12:00 UTC</p>
    </body></html>
    """
    campaign = parse_booster_article(
        "New Booster Campaign", html, "https://example.com/booster", Decimal("1")
    )
    assert campaign is not None
    assert campaign.cost == "3 USDC"
    assert len(campaign.tasks) == 2
    assert len(campaign.reward_groups) == 2
    fixed, lucky = campaign.reward_groups
    assert fixed.tier_label == "Bronze"
    assert fixed.eligibility == "Complete both tasks"
    assert fixed.slots == 1000
    assert fixed.reward_per_slot == Decimal("10")
    assert lucky.random_winners is True
    assert lucky.winner_count == 100
    assert lucky.reward_per_slot == Decimal("100")
