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


async def test_spot_does_not_merge_global_rank_into_exchange_snapshot() -> None:
    service = object.__new__(MarketService)
    exchange = MarketSnapshot(symbol="BTC", price=100, source="Binance")
    service.providers = [FakeProvider(0, exchange)]

    async def forbidden_global_lookup(_symbol):
        raise AssertionError("global providers must not enrich exchange snapshots")

    service._global_lookup = forbidden_global_lookup
    result = await service.spot("BTC")
    assert result is exchange
    assert result.rank is None


async def test_alpha_returns_only_binance_alpha_snapshot() -> None:
    service = object.__new__(MarketService)
    alpha = MarketSnapshot(symbol="ABC", price=1.25, source="Binance Alpha")

    class AlphaProvider:
        async def lookup(self, _symbol):
            return alpha

    service.alpha_provider = AlphaProvider()

    async def forbidden_global_lookup(_symbol):
        raise AssertionError("global providers must not enrich Binance Alpha")

    service._global_lookup = forbidden_global_lookup
    result = await service.alpha("ABC")
    assert result is alpha
    assert result.source == "Binance Alpha"


async def test_futures_returns_only_selected_exchange_snapshot() -> None:
    service = object.__new__(MarketService)
    futures = MarketSnapshot(symbol="BTC", price=100, source="Binance USDⓈ-M Perpetual")
    service.futures_providers = [FakeProvider(0, futures)]
    result = await service.futures("BTC")
    assert result is futures
    assert result.source == "Binance USDⓈ-M Perpetual"


async def test_priority_lookup_is_bounded_by_one_timeout_window() -> None:
    service = object.__new__(MarketService)
    preferred = MarketSnapshot(symbol="BTC", price=100, source="Binance")
    fallback = MarketSnapshot(symbol="BTC", price=101, source="OKX")
    started = asyncio.get_running_loop().time()
    result = await service._parallel_priority(
        [FakeProvider(0.08, preferred), FakeProvider(0.08, fallback)],
        "BTC",
        timeout_seconds=0.2,
    )
    elapsed = asyncio.get_running_loop().time() - started
    assert result is preferred
    assert elapsed < 0.14


async def test_priority_lookup_attempts_binance_before_fallbacks() -> None:
    service = object.__new__(MarketService)
    calls = []

    class OrderedProvider:
        def __init__(self, name, result):
            self.name = name
            self.result = result

        async def lookup(self, _symbol):
            calls.append(self.name)
            return self.result

    binance = MarketSnapshot(symbol="BTC", price=100, source="Binance")
    okx = MarketSnapshot(symbol="BTC", price=101, source="OKX")
    result = await service._priority_lookup(
        [OrderedProvider("Binance", binance), OrderedProvider("OKX", okx)],
        "BTC",
    )

    assert result is binance
    assert set(calls) == {"Binance", "OKX"}


async def test_priority_lookup_uses_fallback_only_after_binance_fails() -> None:
    service = object.__new__(MarketService)
    calls = []

    class OrderedProvider:
        def __init__(self, name, result):
            self.name = name
            self.result = result

        async def lookup(self, _symbol):
            calls.append(self.name)
            return self.result

    okx = MarketSnapshot(symbol="BTC", price=101, source="OKX")
    result = await service._priority_lookup(
        [OrderedProvider("Binance", None), OrderedProvider("OKX", okx)],
        "BTC",
    )

    assert result is okx
    assert set(calls) == {"Binance", "OKX"}


async def test_priority_lookup_uses_first_available_exchange_in_exact_order() -> None:
    service = object.__new__(MarketService)
    calls = []

    class OrderedProvider:
        def __init__(self, name, result):
            self.name = name
            self.result = result

        async def lookup(self, _symbol):
            calls.append(self.name)
            return self.result

    bitget = MarketSnapshot(symbol="BTC", price=102, source="Bitget")
    result = await service._priority_lookup(
        [
            OrderedProvider("Binance", None),
            OrderedProvider("OKX", None),
            OrderedProvider("Bitget", bitget),
            OrderedProvider("Bybit", MarketSnapshot(symbol="BTC", price=103, source="Bybit")),
        ],
        "BTC",
    )

    assert result is bitget
    assert set(calls) == {"Binance", "OKX", "Bitget", "Bybit"}


async def test_configured_market_priority_and_alpha_separation() -> None:
    service = MarketService()
    try:
        assert [provider.__class__.__name__ for provider in service.providers] == [
            "BinanceSpotProvider",
            "OKXSpotProvider",
            "BitgetSpotProvider",
            "BybitSpotProvider",
            "MEXCSpotProvider",
            "GateIOSpotProvider",
            "KuCoinSpotProvider",
            "KrakenSpotProvider",
            "BingXSpotProvider",
            "CoinbaseSpotProvider",
            "HTXSpotProvider",
            "UpbitSpotProvider",
            "WEEXSpotProvider",
        ]
        assert service.alpha_provider.__class__.__name__ == "BinanceAlphaProvider"
        assert all(
            provider.__class__.__name__ != "BinanceAlphaProvider"
            for provider in service.providers
        )
        assert [provider.__class__.__name__ for provider in service.futures_providers] == [
            "BinanceFuturesProvider",
            "OKXFuturesProvider",
            "BitgetFuturesProvider",
            "BybitFuturesProvider",
            "MEXCFuturesProvider",
            "GateIOFuturesProvider",
            "KuCoinFuturesProvider",
            "KrakenFuturesProvider",
            "BingXFuturesProvider",
        ]
    finally:
        await service.close()
