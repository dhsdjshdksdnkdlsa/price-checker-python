import asyncio

from app.markets.models import MarketSnapshot
from app.markets.service import MarketService


class FakeProvider:
    def __init__(self, delay: float, result: MarketSnapshot | None) -> None:
        self.delay = delay
        self.result = result

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        await asyncio.sleep(self.delay)
        return self.result


async def test_strict_priority_waits_for_first_provider() -> None:
    service = object.__new__(MarketService)
    preferred = MarketSnapshot(symbol="BTC", price=100, source="Binance")
    fallback = MarketSnapshot(symbol="BTC", price=101, source="OKX")
    result = await service._parallel_priority(
        [FakeProvider(0.02, preferred), FakeProvider(0.001, fallback)],
        "BTC",
        timeout_seconds=0.1,
    )
    assert result is preferred


async def test_fallback_only_when_higher_priority_has_no_data() -> None:
    service = object.__new__(MarketService)
    fallback = MarketSnapshot(symbol="BTC", price=101, source="OKX")
    result = await service._parallel_priority(
        [FakeProvider(0.001, None), FakeProvider(0.001, fallback)],
        "BTC",
        timeout_seconds=0.1,
    )
    assert result is fallback


async def test_timed_out_provider_allows_next_exchange() -> None:
    service = object.__new__(MarketService)
    fallback = MarketSnapshot(symbol="BTC", price=101, source="OKX")
    result = await service._parallel_priority(
        [FakeProvider(0.2, None), FakeProvider(0.001, fallback)],
        "BTC",
        timeout_seconds=0.03,
    )
    assert result is fallback
