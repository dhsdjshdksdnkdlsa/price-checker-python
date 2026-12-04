import asyncio

from app.markets.models import MarketSnapshot
from app.markets.service import MarketService


class FakeProvider:
    def __init__(self, name: str, delay: float, result: MarketSnapshot | None) -> None:
        self.name = name
        self.delay = delay
        self.result = result

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        await asyncio.sleep(self.delay)
        return self.result


async def test_priority_prefers_first_source_when_both_finish_before_deadline() -> None:
    service = object.__new__(MarketService)
    preferred = MarketSnapshot(symbol="BTC", price=100, source="preferred")
    fast_fallback = MarketSnapshot(symbol="BTC", price=101, source="fallback")
    result = await service._parallel_priority(
        [
            FakeProvider("preferred", 0.02, preferred),
            FakeProvider("fallback", 0.001, fast_fallback),
        ],
        "BTC",
        timeout_seconds=0.1,
    )
    assert result is preferred


async def test_slow_first_source_does_not_block_fallback() -> None:
    service = object.__new__(MarketService)
    fallback = MarketSnapshot(symbol="BTC", price=101, source="fallback")
    result = await service._parallel_priority(
        [FakeProvider("slow", 0.2, None), FakeProvider("fallback", 0.001, fallback)],
        "BTC",
        timeout_seconds=0.03,
    )
    assert result is fallback
