from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class BingXSpotProvider:
    BASE = "https://open-api.bingx.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        pair = f"{symbol.upper()}-USDT"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/openApi/spot/v1/ticker/24hr", params={"symbol": pair}
            )
            item = payload.get("data", {})
            if isinstance(item, list):
                item = item[0]
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["lastPrice"]),
                volume_24h=float(item["quoteVolume"]),
                high_24h=float(item["highPrice"]),
                low_24h=float(item["lowPrice"]),
                change_24h=float(item["priceChangePercent"]),
                source="BingX",
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
