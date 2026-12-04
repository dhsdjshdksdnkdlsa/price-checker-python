import pytest

from app.markets.kraken_futures import KrakenFuturesProvider


class FakeHttp:
    async def get_json(self, url, **kwargs):
        return {
            "tickers": [
                {
                    "symbol": "PF_XBTUSD",
                    "last": "95000",
                    "vol24h": "12",
                    "high": "96000",
                    "low": "93000",
                    "change24h": "1.5",
                }
            ]
        }


@pytest.mark.asyncio
async def test_kraken_btc_futures_maps_btc_to_xbt() -> None:
    provider = KrakenFuturesProvider(FakeHttp())
    snapshot = await provider.lookup("BTC")
    assert snapshot is not None
    assert snapshot.price == 95000
    assert snapshot.volume_24h == 1_140_000
    assert snapshot.source == "Kraken Futures"
    assert snapshot.market_type == "futures"
