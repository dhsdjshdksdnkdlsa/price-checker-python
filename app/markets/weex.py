from app.services.http import HttpClient
from app.markets.models import MarketSnapshot


class WEEXSpotProvider:
    BASE = "https://api-spot.weex.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        pair = f"{symbol.upper()}USDT"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v3/market/ticker/24hr", params={"symbol": pair}
            )
            item = payload[0] if isinstance(payload, list) else payload
            price = float(item["lastPrice"])
            opening = float(item["openPrice"])
            return MarketSnapshot(
                symbol=symbol.upper(), price=price,
                volume_24h=float(item["quoteVolume"]),
                high_24h=float(item["highPrice"]), low_24h=float(item["lowPrice"]),
                change_24h=float(item["priceChangePercent"]),
                change_1h=None,
                source="WEEX",
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
