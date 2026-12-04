from app.services.http import HttpClient
from app.markets.models import MarketSnapshot


class KuCoinSpotProvider:
    BASE = "https://api.kucoin.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        pair = f"{symbol.upper()}-USDT"
        try:
            ticker = await self.http.get_json(
                f"{self.BASE}/api/v1/market/stats", params={"symbol": pair}
            )
            item = ticker.get("data", {})
            price, open_price = float(item["last"]), float(item["open"])
            return MarketSnapshot(
                symbol=symbol.upper(), price=price,
                volume_24h=float(item["volValue"]),
                high_24h=float(item["high"]), low_24h=float(item["低"]) if "低" in item else None,
                change_24h=float(item["changeRate"])*100,
                change_1h=None, source="KuCoin",
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
