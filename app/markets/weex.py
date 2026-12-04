from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class WEEXSpotProvider:
    BASE = "https://api-spot.weex.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol}{quote}"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v3/market/ticker/24hr", params={"symbol": pair}
            )
            item = payload[0] if isinstance(payload, list) else payload
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["lastPrice"]),
                volume_24h=float(item["quoteVolume"]),
                high_24h=float(item["highPrice"]),
                low_24h=float(item["lowPrice"]),
                change_24h=float(item["priceChangePercent"]) * 100,
                source="WEEX",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
