import pytest

from app.markets.binance_alpha import BinanceAlphaProvider


class FakeHttp:
    def __init__(self):
        self.calls = []

    async def get_json(self, url, *, params=None):
        self.calls.append((url, params))
        if url.endswith("/token/list"):
            return {"data": [{"symbol": "ABC", "alphaId": "ALPHA_175"}]}
        if url.endswith("/ticker"):
            return {
                "data": {
                    "lastPrice": "1.25",
                    "quoteVolume": "1000",
                    "highPrice": "1.5",
                    "lowPrice": "1.0",
                    "priceChangePercent": "2.5",
                }
            }
        if url.endswith("/klines"):
            return {
                "data": [
                    [0, "1", "1", "1", "1.1", "0", 0, "10"],
                    [0, "1.1", "1.3", "1.1", "1.2", "0", 0, "20"],
                ]
            }
        raise AssertionError(url)


@pytest.mark.asyncio
async def test_alpha_uses_alpha_id_without_duplicate_prefix():
    http = FakeHttp()
    provider = BinanceAlphaProvider(http)

    snapshot = await provider.lookup("ABC")

    assert snapshot is not None
    assert snapshot.source == "Binance Alpha"
    assert snapshot.price == 1.25
    assert http.calls[1][1] == {"symbol": "ALPHA_175USDT"}
    assert http.calls[2][1] == {
        "symbol": "ALPHA_175USDT",
        "interval": "1h",
        "limit": 2,
    }
