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


class DelayedProvider:
    def __init__(self, source, price, delay):
        self.source = source
        self.price = price
        self.delay = delay

    async def lookup(self, symbol):
        import asyncio

        await asyncio.sleep(self.delay)
        return MarketSnapshot(symbol=symbol, price=self.price, source=self.source)


@pytest.mark.asyncio
async def test_first_spot_hit_returns_first_exchange_that_crosses_target() -> None:
    service = MarketService()
    service.providers = [
        DelayedProvider("Binance", 49000, 0.08),
        DelayedProvider("OKX", 49700, 0.01),
        DelayedProvider("Bitget", 48000, 0.12),
    ]
    try:
        hit = await service.first_spot_hit("BTC", 49800, "below")
        assert hit is not None
        assert hit.source == "OKX"
        assert hit.price == 49700
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_first_spot_hit_returns_none_when_no_exchange_crosses() -> None:
    service = MarketService()
    service.providers = [
        DelayedProvider("Binance", 50000, 0.01),
        DelayedProvider("OKX", 51000, 0.02),
    ]
    try:
        assert await service.first_spot_hit("BTC", 49800, "below") is None
    finally:
        await service.close()
