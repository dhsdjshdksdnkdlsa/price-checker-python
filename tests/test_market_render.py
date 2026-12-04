from app.markets.models import MarketSnapshot
from app.markets.render import render_market


def test_market_message_shows_global_rank_quantity_and_ath_atl() -> None:
    snapshot = MarketSnapshot(
        symbol="BTC",
        price=100000,
        rank=1,
        volume_24h=1000000000,
        volume_1h=50000000,
        high_24h=101000,
        low_24h=99000,
        change_24h=2.5,
        change_1h=0.5,
        source="Binance",
    )
    message = render_market(snapshot, 2, include_rank=True)
    assert "BTC / USDT  Rank #1" in message
    assert "2 BTC : $200,000" in message
    assert "24h ATH: $101,000" in message
    assert "24h ATL: $99,000" in message
    assert "Source: Binance" in message


def test_rank_is_hidden_for_alpha_and_prep_outputs() -> None:
    snapshot = MarketSnapshot(
        symbol="BTC",
        price=100000,
        rank=1,
        source="Binance Alpha",
    )
    message = render_market(snapshot)
    assert "BTC / USDT" in message
    assert "Rank" not in message
    assert "Global rank" not in message



def test_market_message_displays_requested_quote_asset() -> None:
    snapshot = MarketSnapshot(
        symbol="BTC",
        price=95000,
        quote_asset="USDC",
        source="Binance",
    )
    message = render_market(snapshot)
    assert "BTC / USDC" in message
    assert "USDC" in message
