import logging
from app.markets.models import MarketSnapshot
from app.markets.coingecko import CoinGeckoProvider
from app.markets.binance import BinanceSpotProvider
from app.services.http import HttpClient

logger = logging.getLogger(__name__)


class MarketService:
    def __init__(self) -> None:
        self.http = HttpClient()
        self.coingecko = CoinGeckoProvider(self.http)
        self.binance = BinanceSpotProvider(self.http)

    async def spot(self, symbol: str) -> MarketSnapshot | None:
        # Configured initial priority: Binance spot, then CoinGecko fallback.
        snapshot = await self.binance.lookup(symbol)
        if snapshot is None:
            snapshot = await self.coingecko.lookup(symbol)
        if snapshot is None:
            return None
        try:
            global_data = await self.coingecko.lookup(symbol)
            if global_data is not None:
                snapshot.rank = global_data.rank
        except Exception:
            logger.warning("Global rank enrichment unavailable for %s", symbol)
        return snapshot

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        # Official Binance Alpha-specific adapter is not yet implemented.
        return None

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        # Never report spot values as perpetual futures values.
        return None

    async def close(self) -> None:
        await self.http.close()
