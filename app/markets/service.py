import logging
from app.markets.models import MarketSnapshot
from app.markets.coingecko import CoinGeckoProvider
from app.markets.binance import BinanceSpotProvider
from app.markets.binance_alpha import BinanceAlphaProvider
from app.markets.binance_futures import BinanceFuturesProvider
from app.markets.okx import OKXSpotProvider
from app.markets.bitget import BitgetSpotProvider
from app.markets.bybit import BybitSpotProvider
from app.markets.mexc import MEXCSpotProvider
from app.markets.gateio import GateIOSpotProvider
from app.markets.kucoin import KuCoinSpotProvider
from app.services.http import HttpClient

logger = logging.getLogger(__name__)


class MarketService:
    def __init__(self) -> None:
        self.http = HttpClient()
        self.coingecko = CoinGeckoProvider(self.http)
        self.alpha_provider = BinanceAlphaProvider(self.http)
        self.futures_provider = BinanceFuturesProvider(self.http)
        self.providers = [
            self.alpha_provider,
            BinanceSpotProvider(self.http),
            OKXSpotProvider(self.http),
            BitgetSpotProvider(self.http),
            BybitSpotProvider(self.http),
            MEXCSpotProvider(self.http),
            GateIOSpotProvider(self.http),
            KuCoinSpotProvider(self.http),
        ]

    async def _add_global_rank(self, snapshot: MarketSnapshot) -> MarketSnapshot:
        try:
            global_data = await self.coingecko.lookup(snapshot.symbol)
            if global_data is not None:
                snapshot.rank = global_data.rank
        except Exception:
            logger.warning("Global rank enrichment unavailable for %s", snapshot.symbol)
        return snapshot

    async def spot(self, symbol: str) -> MarketSnapshot | None:
        for provider in self.providers:
            try:
                snapshot = await provider.lookup(symbol)
            except Exception:
                logger.exception("Spot provider failed for %s", symbol)
                continue
            if snapshot is not None:
                return await self._add_global_rank(snapshot)
        try:
            return await self.coingecko.lookup(symbol)
        except Exception:
            logger.exception("CoinGecko fallback failed for %s", symbol)
            return None

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        try:
            snapshot = await self.alpha_provider.lookup(symbol)
            return await self._add_global_rank(snapshot) if snapshot else None
        except Exception:
            logger.exception("Binance Alpha lookup failed for %s", symbol)
            return None

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        try:
            snapshot = await self.futures_provider.lookup(symbol)
            return await self._add_global_rank(snapshot) if snapshot else None
        except Exception:
            logger.exception("Binance futures lookup failed for %s", symbol)
            return None

    async def close(self) -> None:
        await self.http.close()
