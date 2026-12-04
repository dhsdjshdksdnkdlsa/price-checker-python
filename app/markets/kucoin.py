from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class KuCoinSpotProvider:
    BASE = "https://api.kucoin.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol}-{quote}"
        try:
            ticker = await self.http.get_json(
                f"{self.BASE}/api/v1/market/stats", params={"symbol": pair}
            )
            item = ticker.get("data", {})
            price = float(item["last"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item["volValue"]),
                high_24h=float(item["high"]),
                low_24h=float(item["low"]),
                change_24h=float(item["changeRate"]) * 100,
                change_1h=None,
                source="KuCoin",
                quote_asset=quote,
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
