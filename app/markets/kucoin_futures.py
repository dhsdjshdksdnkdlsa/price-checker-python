from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class KuCoinFuturesProvider:
    BASE = "https://api-futures.kucoin.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        base = "XBT" if symbol.upper() == "BTC" else symbol.upper()
        contract = f"{base}USDTM"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v1/ticker", params={"symbol": contract}
            )
            item = payload.get("data", {})
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["price"]),
                volume_24h=float(item["volValue"]),
                high_24h=float(item["high"]),
                low_24h=float(item["low"]),
                change_24h=float(item["priceChgPct"]) * 100,
                source="KuCoin Perpetual",
                market_type="perpetual",
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
