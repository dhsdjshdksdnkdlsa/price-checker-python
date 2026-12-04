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
        self.providers = [
            self.alpha_provider,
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

    async def _global_lookup(self, symbol: str) -> MarketSnapshot | None:
        for provider in (self.coingecko, self.coinmarketcap, self.coinpaprika):
            try:
                result = await provider.lookup(symbol)
            except Exception:
                logger.warning("Global market source failed for %s", symbol, exc_info=True)
                continue
            if result is not None:
                return result
        return None

    async def _add_global_rank(self, snapshot: MarketSnapshot) -> MarketSnapshot:
        try:
            global_data = await self._global_lookup(snapshot.symbol)
            if global_data is not None:
                snapshot.rank = global_data.rank
        except Exception:
            logger.warning("Global rank enrichment unavailable for %s", snapshot.symbol)
        return snapshot

    async def _priority_lookup(
        self, providers, symbol: str, per_provider_wait: float = 1.5
    ) -> MarketSnapshot | None:
        tasks = [asyncio.create_task(provider.lookup(symbol)) for provider in providers]
        try:
            for provider, task in zip(providers, tasks):
                try:
                    snapshot = await asyncio.wait_for(
                        asyncio.shield(task), timeout=per_provider_wait
                    )
                except TimeoutError:
                    logger.debug(
                        "Market source %s exceeded priority wait for %s",
                        provider.__class__.__name__,
                        symbol,
                    )
                    continue
                except Exception:
                    logger.warning(
                        "Market source %s failed for %s",
                        provider.__class__.__name__,
                        symbol,
                        exc_info=True,
                    )
                    continue
                if snapshot is not None:
                    return snapshot
            return None
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def spot(self, symbol: str) -> MarketSnapshot | None:
        snapshot = await self._priority_lookup(self.providers, symbol)
        if snapshot is not None:
            return await self._add_global_rank(snapshot)
        return await self._global_lookup(symbol)

    async def spot_all(self, symbol: str) -> list[MarketSnapshot]:
        """Fetch all alert-monitored exchanges concurrently in priority order."""
        providers = self.providers[1:10]
        results = await asyncio.gather(
            *(provider.lookup(symbol) for provider in providers),
            return_exceptions=True,
        )
        snapshots = []
        for provider, result in zip(providers, results):
            if isinstance(result, Exception):
                logger.warning(
                    "Alert market source %s failed for %s: %r",
                    provider.__class__.__name__,
                    symbol,
                    result,
                )
                continue
            if result is not None:
                snapshots.append(result)
        return snapshots

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        try:
            snapshot = await self.alpha_provider.lookup(symbol)
            return await self._add_global_rank(snapshot) if snapshot else None
        except Exception:
            logger.exception("Binance Alpha lookup failed for %s", symbol)
            return None

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        snapshot = await self._priority_lookup(self.futures_providers, symbol)
        return await self._add_global_rank(snapshot) if snapshot is not None else None

    async def price_by_contract(self, contract: str) -> float | None:
        try:
            return await self.coingecko.price_by_contract(contract)
        except Exception:
            logger.warning("Contract price lookup failed for %s", contract, exc_info=True)
            return None

    async def close(self) -> None:
        await self.http.close()
