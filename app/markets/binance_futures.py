import asyncio
import logging

from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient

logger = logging.getLogger(__name__)


class BinanceFuturesProvider:
    BASES = (
        "https://fapi.binance.com",
        "https://fapi1.binance.com",
        "https://fapi2.binance.com",
        "https://fapi3.binance.com",
    )

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def _lookup_host(self, base: str, symbol: str, quote: str) -> MarketSnapshot:
        pair = f"{symbol}{quote}"
        ticker, candles = await asyncio.gather(
            self.http.get_json(f"{base}/fapi/v1/ticker/24hr", params={"symbol": pair}),
            self.http.get_json(
                f"{base}/fapi/v1/klines",
                params={"symbol": pair, "interval": "1h", "limit": 1},
            ),
        )
        candle = candles[-1]
        price, open_price = float(ticker["lastPrice"]), float(candle[1])
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=price,
            volume_24h=float(ticker["quoteVolume"]),
            volume_1h=float(candle[7]),
            high_24h=float(ticker["highPrice"]),
            low_24h=float(ticker["lowPrice"]),
            change_24h=float(ticker["priceChangePercent"]),
            change_1h=((price - open_price) / open_price * 100) if open_price else None,
            source="Binance USDⓈ-M Perpetual",
            market_type="perpetual",
            quote_asset=quote,
        )

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        tasks = {
            asyncio.create_task(self._lookup_host(base, symbol, quote)): base
            for base in self.BASES
        }
        errors = []
        try:
            for task in asyncio.as_completed(tasks):
                try:
                    snapshot = await task
                    logger.info(
                        "Binance futures lookup succeeded for %s/%s",
                        symbol,
                        quote,
                    )
                    return snapshot
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    errors.append(f"{type(exc).__name__}: {exc}")
            logger.warning(
                "All Binance futures endpoints failed for %s/%s: %s",
                symbol,
                quote,
                " | ".join(errors[-4:]),
            )
            return None
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
