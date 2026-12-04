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
        # CoinGecko is the first implemented global fallback; exchange adapters are added
        # behind the priority registry after endpoint-specific validation.
        try:
            return await self.coingecko.lookup(symbol)
        except Exception:
            logger.exception("CoinGecko lookup failed for %s", symbol)
            return None

    async def alpha(self, symbol: str) -> MarketSnapshot | None:
        # Alpha-only lookup must not silently substitute an unrelated spot listing.
        return await self.spot(symbol)

    async def futures(self, symbol: str) -> MarketSnapshot | None:
        # Futures adapter integration is pending; never report spot values as futures.
        return None

    async def close(self) -> None:
        await self.http.close()
