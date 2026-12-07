from app.trackers.binance_alpha_airdrop_source import (
    campaign_status,
    parse_alpha_airdrop_article,
)


def test_alpha_article_parser_extracts_all_required_verified_fields() -> None:
    html = """
    <html><body>
      <h2>Campaign Details</h2>
      <p>Token: SAMPLE</p>
      <p>Network: BNB Chain</p>
      <p>Required Alpha Points: 200</p>
      <p>Cost: 10 USDT</p>
      <p>Type: FSFC</p>
      <p>Total Slots: 100,000</p>
      <p>Airdrop Start: 04 Dec 2026 · 09:00 UTC</p>
      <p>Contract Address: 0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</p>
    </body></html>
    """
    item = parse_alpha_airdrop_article("New Alpha Airdrop: SAMPLE", html)
    assert item is not None
    assert item.ready_for_announcement()
    assert item.token == "SAMPLE"
    assert item.network == "BNB Chain"
    assert item.required_points == "200"
    assert item.cost == "10 USDT"
    assert item.total_slots == "100,000"
    assert item.start_utc == "2026-12-04T09:00:00+00:00"
    assert campaign_status(item) in {"upcoming", "active"}


def test_alpha_article_parser_does_not_fill_missing_fields() -> None:
    item = parse_alpha_airdrop_article(
        "New Alpha Airdrop: SAMPLE",
        "<p>Token: SAMPLE</p><p>Network: BNB Chain</p>",
    )
    assert item is not None
    assert not item.ready_for_announcement()


def test_parser_ignores_non_airdrop_articles() -> None:
    assert parse_alpha_airdrop_article("New Binance Alpha Listing", "<p>Token: SAMPLE</p>") is None


def test_alpha_postponement_is_detected_without_a_verified_new_start() -> None:
    html = """
    <p>Token: SAMPLE</p>
    <p>Network: BNB Chain</p>
    <p>Contract Address: 0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</p>
    <p>The airdrop has been postponed. A new start time will be announced later.</p>
    """
    item = parse_alpha_airdrop_article("Binance Alpha Airdrop Postponed: SAMPLE", html)
    assert item is not None
    assert item.postponed
    assert campaign_status(item) == "postponed"


def test_alpha_postponement_with_verified_new_start_returns_to_upcoming() -> None:
    html = """
    <p>Token: SAMPLE</p>
    <p>Network: BNB Chain</p>
    <p>Required Alpha Points: 200</p>
    <p>Cost: 10 USDT</p>
    <p>Type: FSFC</p>
    <p>Total Slots: 100,000</p>
    <p>Airdrop Start: 05 Dec 2027 · 09:00 UTC</p>
    <p>Contract Address: 0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</p>
    <p>Previously postponed, now rescheduled.</p>
    """
    item = parse_alpha_airdrop_article("Binance Alpha Airdrop Postponed: SAMPLE", html)
    assert item is not None
    assert not item.postponed
    assert item.ready_for_announcement()
    assert campaign_status(item) == "upcoming"
