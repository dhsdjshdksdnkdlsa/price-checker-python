import pytest

from app.markets.binance import BinanceSpotProvider


class FakeHttp:
    def __init__(self):
        self.calls = []

    async def get_json(self, url, *, params=None, headers=None):
        self.calls.append(params)
        if url.endswith("/ticker/24hr"):
            return {
                "lastPrice": "100",
                "quoteVolume": "5000",
                "highPrice": "105",
                "lowPrice": "95",
                "priceChangePercent": "2",
            }
        return [
            [0, "98", "102", "97", "99", "1", 0, "2500"],
            [0, "99", "103", "98", "100", "1", 0, "2600"],
        ]


@pytest.mark.asyncio
async def test_only_four_approved_binance_stock_tokens_are_allowed() -> None:
    http = FakeHttp()
    provider = BinanceSpotProvider(http)
    assert await provider.lookup("MSFTB") is None
    assert http.calls == []
    allowed = await provider.lookup("TSLAB")
    assert allowed is not None
    assert http.calls[0]["symbol"] == "TSLABUSDT"
