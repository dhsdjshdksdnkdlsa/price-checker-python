import asyncio
import logging

from app.markets.binance import BinanceSpotProvider
from app.markets.binance_alpha import BinanceAlphaProvider
from app.markets.binance_futures import BinanceFuturesProvider
from app.markets.bingx import BingXSpotProvider
from app.markets.bingx_futures import BingXFuturesProvider
from app.markets.bitget import BitgetSpotProvider
from app.markets.bitget_futures import BitgetFuturesProvider
from app.markets.bybit import BybitSpotProvider
from app.markets.bybit_futures import BybitFuturesProvider
from app.markets.coinbase import CoinbaseSpotProvider
from app.markets.coingecko import CoinGeckoProvider
from app.markets.coinmarketcap import CoinMarketCapProvider
from app.markets.coinpaprika import CoinPaprikaProvider
from app.markets.gateio import GateIOSpotProvider
from app.markets.gateio_futures import GateIOFuturesProvider
from app.markets.htx import HTXSpotProvider
from app.markets.kraken import KrakenSpotProvider
from app.markets.kraken_futures import KrakenFuturesProvider
from app.markets.kucoin import KuCoinSpotProvider
from app.markets.kucoin_futures import KuCoinFuturesProvider
from app.markets.mexc import MEXCSpotProvider
from app.markets.mexc_futures import MEXCFuturesProvider
from app.markets.models import MarketSnapshot
from app.markets.okx import OKXSpotProvider
from app.markets.okx_futures import OKXFuturesProvider
from app.markets.upbit import UpbitSpotProvider
from app.markets.weex import WEEXSpotProvider
from app.services.http import HttpClient

logger = logging.getLogger(__name__)


class MarketService:
    def __init__(self, coinmarketcap_api_key: str = "") -> None:
        self.http = HttpClient(timeout=5.0, max_attempts=2)
        self.coingecko = CoinGeckoProvider(self.http)
        self.coinmarketcap = CoinMarketCapProvider(self.http, coinmarketcap_api_key)
        self.coinpaprika = CoinPaprikaProvider(self.http)
        self.alpha_provider = BinanceAlphaProvider(self.http)
        # /coin uses regular spot exchanges; Binance Alpha is exclusive to /alpha.
        self.providers = [
            BinanceSpotProvider(self.http),
            OKXSpotProvider(self.http),
            BitgetSpotProvider(self.http),
            BybitSpotProvider(self.http),
            MEXCSpotProvider(self.http),
            GateIOSpotProvider(self.http),
            KuCoinSpotProvider(self.http),
            KrakenSpotProvider(self.http),
            BingXSpotProvider(self.http),
            CoinbaseSpotProvider(self.http),
            HTXSpotProvider(self.http),
            UpbitSpotProvider(self.http),
            WEEXSpotProvider(self.http),
        ]
        self.futures_providers = [
            BinanceFuturesProvider(self.http),
            OKXFuturesProvider(self.http),
            BitgetFuturesProvider(self.http),
            BybitFuturesProvider(self.http),
            MEXCFuturesProvider(self.http),
            GateIOFuturesProvider(self.http),
            KuCoinFuturesProvider(self.http),
            KrakenFuturesProvider(self.http),
            BingXFuturesProvider(self.http),
        ]

    async def _parallel_priority(
        self, providers, symbol: str, timeout_seconds: float
    ) -> MarketSnapshot | None:
        # Query all exchanges concurrently, but choose the first usable result
        # in the configured priority order. This preserves source priority
        # while keeping the total wait bounded by one timeout window.
        async def lookup(provider):
            try:
                return await asyncio.wait_for(provider.lookup(symbol), timeout=timeout_seconds)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Market source %s failed for %s: %r",
                    provider.__class__.__name__,
                    symbol,
                    exc,
                )
                return None

        results = await asyncio.gather(*(lookup(provider) for provider in providers))
        for snapshot in results:
            if snapshot is not None and snapshot.price is not None:
                return snapshot
        return None

    async def _global_lookup(self, symbol: str) -> MarketSnapshot | None:
        from app.markets.pairs import split_pair

        base, quote = split_pair(symbol)
        if quote != "USDT":
            return None
        providers = (self.coingecko, self.coinmarketcap, self.coinpaprika)
        snapshot = await self._parallel_priority(providers, base, timeout_seconds=1.0)
        if snapshot is not None:
            snapshot.quote_asset = "USD"
        return snapshot

    async def _priority_lookup(self, providers, symbol: str) -> MarketSnapshot | None:
        # Strictly query exchanges one at a time in the configured order.
        # Return the first exchange with a usable price; never let a faster
        # lower-priority exchange beat an earlier exchange.
        for provider in providers:
            try:
                snapshot = await asyncio.wait_for(provider.lookup(symbol), timeout=2.0)
                if snapshot is not None and snapshot.price is not None:
                    return snapshot
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Market source %s failed for %s; trying next priority: %r",
                    provider.__class__.__name__,
                    symbol,
                    exc,
                )
        return None

    async def spot(self, symbol: str) -> MarketSnapshot | None:
        snapshot = await self._priority_lookup(self.providers, symbol)
        if snapshot is not None:
            return snapshot
        # Alpha assets are a final exchange source for USDT pairs only.
        # Regular spot exchanges always retain priority over Binance Alpha.
        from app.markets.pairs import split_pair

        base, quote = split_pair(symbol)
        if quote == "USDT":
            snapshot = await self.alpha(base)
            if snapshot is not None:
                snapshot.quote_asset = "USDT"
                return snapshot
        # If no exchange lists the pair, use one global provider as the
        # complete fallback snapshot. Never merge its fields into an exchange.
        return await self._global_lookup(symbol)

    async def spot_all(self, symbol: str) -> list[MarketSnapshot]:
        """Fetch monitored exchanges concurrently, preserving response arrival order."""
        providers = self.providers[:9]
        tasks = {
            asyncio.create_task(provider.lookup(symbol)): provider
            for provider in providers
        }
        snapshots: list[MarketSnapshot] = []
        try:
            pending = set(tasks)
            deadline = asyncio.get_running_loop().time() + 3.0
            done, pending = await asyncio.wait(
                pending, timeout=max(0.0, deadline - asyncio.get_running_loop().time()),
                return_when=asyncio.FIRST_COMPLETED
            )
            while done:
                for task in done:
                    provider = tasks[task]
                    try:
                        snapshot = task.result()
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning(
                            "Alert market source %s failed for %s: %r",
                            provider.__class__.__name__,
                            symbol,
                            exc,
                        )
                        continue
                    if snapshot is not None and snapshot.price is not None:
                        snapshots.append(snapshot)
                if not pending:
                    break
                done, pending = await asyncio.wait(
                    pending,
                    timeout=max(0.0, deadline - asyncio.get_running_loop().time()),
                    return_when=asyncio.FIRST_COMPLETED,
                )
            return snapshots
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


    async def first_spot_hit(
        self, symbol: str, target: float, direction: str, timeout_seconds: float = 3.0
    ) -> MarketSnapshot | None:
        """Return as soon as an exchange reports a price crossing the target."""
        if direction not in {"above", "below"}:
            raise ValueError("direction must be above or below")
        tasks = {
            asyncio.create_task(provider.lookup(symbol)): provider
            for provider in self.providers[:9]
        }
        pending = set(tasks)
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        try:
            while pending:
                done, pending = await asyncio.wait(
                    pending,
                    timeout=max(0.0, deadline - asyncio.get_running_loop().time()),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not done:
                    break
                for task in done:
                    provider = tasks[task]
                    try:
                        snapshot = task.result()
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning(
                            "Alert market source %s failed for %s: %r",
                            provider.__class__.__name__,
                            symbol,
                            exc,
                        )
                        continue
                    if snapshot is None or snapshot.price is None:
                        continue
                    price = float(snapshot.price)
                    hit = price >= target if direction == "above" else price <= target
                    if hit:
                        return snapshot
            return None
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        try:
            snapshot = await asyncio.wait_for(self.alpha_provider.lookup(symbol), timeout=2.0)
            return snapshot
        except Exception:
            logger.exception("Binance Alpha lookup failed for %s", symbol)
            return None

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        return await self._priority_lookup(self.futures_providers, symbol)

    async def price_by_contract(self, contract: str) -> float | None:
        try:
            return await self.coingecko.price_by_contract(contract)
        except Exception:
            logger.warning("Contract price lookup failed for %s", contract, exc_info=True)
            return None

    async def close(self) -> None:
        await self.http.close()
