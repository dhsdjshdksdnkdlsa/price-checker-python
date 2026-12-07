import asyncio
import logging

from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient

logger = logging.getLogger(__name__)

ALLOWED_BINANCE_STOCK_TOKENS = {"TSLAB", "NVDAB", "GOOGLB", "AAPLB"}
KNOWN_STOCK_BASES = {
    "TSLA",
    "NVDA",
    "GOOGL",
    "AAPL",
    "MSFT",
    "AMZN",
    "META",
    "MSTR",
    "COIN",
    "NFLX",
    "SPY",
    "QQQ",
    "IWM",
    "TQQQ",
    "SQQQ",
}


class BinanceSpotProvider:
    # Binance documents api1-api4 as alternate public REST API endpoints.
    BASES = (
        "https://api.binance.com",
        "https://api-gcp.binance.com",
        "https://data-api.binance.vision",
        "https://api1.binance.com",
        "https://api2.binance.com",
        "https://api3.binance.com",
        "https://api4.binance.com",
        # Separate Binance.US Spot exchange fallback for US-hosted servers.
        "https://api.binance.us",
        "https://api1.binance.us",
        "https://api2.binance.us",
    )

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def _lookup_host(self, base: str, symbol: str, quote: str) -> MarketSnapshot:
        pair = f"{symbol}{quote}"
        ticker, candles = await asyncio.gather(
            self.http.get_json(f"{base}/api/v3/ticker/24hr", params={"symbol": pair}),
            self.http.get_json(
                f"{base}/api/v3/klines",
                params={"symbol": pair, "interval": "1h", "limit": 2},
            ),
        )
        if not isinstance(ticker, dict) or not isinstance(candles, list) or not candles:
            raise ValueError("Unexpected Binance ticker or candle response")
        latest = candles[-1]
        previous = candles[-2] if len(candles) > 1 else latest
        price = float(ticker["lastPrice"])
        prior_close = float(previous[4])
        change_1h = ((price - prior_close) / prior_close * 100) if prior_close else None
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=price,
            volume_24h=float(ticker["quoteVolume"]),
            volume_1h=float(latest[7]),
            high_24h=float(ticker["highPrice"]),
            low_24h=float(ticker["lowPrice"]),
            change_24h=float(ticker["priceChangePercent"]),
            change_1h=change_1h,
            source="Binance.US" if ".binance.us" in base else "Binance",
            quote_asset=quote,
        )

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        if (
            symbol.endswith("B")
            and symbol[:-1] in KNOWN_STOCK_BASES
            and symbol not in ALLOWED_BINANCE_STOCK_TOKENS
        ):
            return None

        tasks = {
            asyncio.create_task(self._lookup_host(base, symbol, quote)): base for base in self.BASES
        }
        errors = []
        try:
            for task in asyncio.as_completed(tasks):
                try:
                    snapshot = await task
                    logger.info(
                        "Binance spot lookup succeeded for %s via %s",
                        f"{symbol}/{quote}",
                        tasks.get(task, "alternate host"),
                    )
                    return snapshot
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    errors.append(f"{type(exc).__name__}: {exc}")
            logger.warning(
                "All Binance spot endpoints failed for %s/%s: %s",
                symbol,
                quote,
                " | ".join(errors[-5:]),
            )
            return None
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
