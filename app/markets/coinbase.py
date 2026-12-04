import asyncio

from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class CoinbaseSpotProvider:
    BASE = "https://api.exchange.coinbase.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        product = f"{symbol}-{quote}"
        try:
            ticker, stats = await asyncio.gather(
                self.http.get_json(f"{self.BASE}/products/{product}/ticker"),
                self.http.get_json(f"{self.BASE}/products/{product}/stats"),
            )
            price, open_price = float(ticker["price"]), float(stats["open"])
            base_volume = float(stats["volume"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=base_volume * price,
                high_24h=float(stats["high"]),
                low_24h=float(stats["low"]),
                change_24h=((price - open_price) / open_price * 100) if open_price else None,
                source="Coinbase",
                quote_asset=quote,
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
