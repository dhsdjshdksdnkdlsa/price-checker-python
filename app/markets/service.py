import logging
from app.markets.models import MarketSnapshot
from app.markets.coingecko import CoinGeckoProvider
from app.services.http import HttpClient

logger = logging.getLogger(__name__)


class MarketService:
    def __init__(self) -> None:
        self.http = HttpClient()
        self.coingecko = CoinGeckoProvider(self.http)

    async def spot(self, symbol: str) -> MarketSnapshot | None:
        # CoinGecko global spot fallback is implemented. Exchange-first adapters
        # remain disabled until their current endpoints are validated.
        try:
            return await self.coingecko.lookup(symbol)
        except Exception:
            logger.exception("CoinGecko lookup failed for %s", symbol)
            return None

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        # Binance Alpha-only data must never be substituted with general spot data.
        # Returns no result until the official Alpha market adapter is implemented.
        return None

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        # Never report spot values as perpetual futures values.
        return None

    async def close(self) -> None:
        await self.http.close()
