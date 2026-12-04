import logging
from app.markets.models import MarketSnapshot
from app.markets.coingecko import CoinGeckoProvider
from app.markets.binance import BinanceSpotProvider
from app.markets.okx import OKXSpotProvider
from app.markets.bybit import BybitSpotProvider
from app.markets.gateio import GateIOSpotProvider
from app.markets.kucoin import KuCoinSpotProvider
from app.services.http import HttpClient

logger = logging.getLogger(__name__)


class MarketService:
    def __init__(self) -> None:
        self.http = HttpClient()
        self.coingecko = CoinGeckoProvider(self.http)
        self.providers = [
            BinanceSpotProvider(self.http),
            OKXSpotProvider(self.http),
            BybitSpotProvider(self.http),
            GateIOSpotProvider(self.http),
            KuCoinSpotProvider(self.http),
        ]

    async def spot(self, symbol: str) -> MarketSnapshot | None:
        snapshot = None
        for provider in self.providers:
            try:
                snapshot = await provider.lookup(symbol)
            except Exception:
                logger.exception("Spot provider failed for %s", symbol)
            if snapshot is not None:
                break
        if snapshot is None:
            try:
                snapshot = await self.coingecko.lookup(symbol)
            except Exception:
                logger.exception("CoinGecko fallback failed for %s", symbol)
                return None
        try:
            global_data = await self.coingecko.lookup(symbol)
            if global_data is not None:
                snapshot.rank = global_data.rank
        except Exception:
            logger.warning("Global rank enrichment unavailable for %s", symbol)
        return snapshot

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        # Binance Alpha-specific adapter is kept separate from general spot markets.
        return None

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        # Spot providers are never used as a substitute for perpetual futures.
        return None

    async def close(self) -> None:
        await self.http.close()
