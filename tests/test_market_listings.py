from types import SimpleNamespace

import pytest

from app.markets.listings import MarketListingScanner


class FakeHttp:
    async def get_json(self, url, *, params=None, headers=None):
        assert url == "https://api.huobi.pro/v1/common/symbols"
        return {
            "status": "ok",
            "data": [
                {
                    "symbol": "btcusdt",
                    "base-currency": "btc",
                    "quote-currency": "usdt",
                    "state": "online",
                },
                {
                    "symbol": "ethusdt",
                    "base-currency": "eth",
                    "quote-currency": "usdt",
                    "state": "offline",
                },
            ],
        }


@pytest.mark.asyncio
async def test_htx_catalogue_accepts_online_status() -> None:
    scanner = MarketListingScanner(
        SimpleNamespace(http=FakeHttp()),
        database=None,
    )

    listings = await scanner._fetch_exchange("htx")

    assert listings == [{"symbol": "BTCUSDT", "base": "BTC", "quote": "USDT"}]


@pytest.mark.asyncio
async def test_alpha_catalogue_filters_invalid_self_quote_tokens() -> None:
    class FakeAlphaProvider:
        async def refresh_tokens(self):
            return {"BTC": "alpha-1", "USDT": "alpha-2"}

    class FakeDatabase:
        def __init__(self):
            self.saved = None

        async def save_market_listings(self, exchange, market_type, listings):
            self.saved = (exchange, market_type, listings)

    database = FakeDatabase()
    scanner = MarketListingScanner(
        SimpleNamespace(alpha_provider=FakeAlphaProvider()),
        database,
    )

    await scanner._scan_alpha()

    assert database.saved == (
        "binance_alpha",
        "alpha",
        [{"symbol": "BTC", "base": "BTC", "quote": "USDT"}],
    )
