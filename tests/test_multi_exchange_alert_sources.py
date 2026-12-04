import pytest

from app.markets.models import MarketSnapshot
from app.markets.service import MarketService


class FakeProvider:
    def __init__(self, source, price):
        self.source = source
        self.price = price

    async def lookup(self, symbol):
        return MarketSnapshot(symbol=symbol, price=self.price, source=self.source)


class FailingProvider:
    async def lookup(self, symbol):
        raise RuntimeError("exchange unavailable")


@pytest.mark.asyncio
async def test_spot_all_keeps_exchange_failures_independent() -> None:
    service = MarketService()
    service.providers = [
        FakeProvider("Binance Alpha", 10),
        FakeProvider("Binance", 11),
        FailingProvider(),
        FakeProvider("Bitget", 12),
        FakeProvider("Bybit", 13),
        FakeProvider("MEXC", 14),
        FakeProvider("Gate.io", 15),
        FakeProvider("KuCoin", 16),
        FakeProvider("Kraken", 17),
        FakeProvider("BingX", 18),
    ]
    try:
        snapshots = await service.spot_all("ABC")
        assert [item.source for item in snapshots] == [
            "Binance",
            "Bitget",
            "Bybit",
            "MEXC",
            "Gate.io",
            "KuCoin",
            "Kraken",
            "BingX",
        ]
    finally:
        await service.close()
