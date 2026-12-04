from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class BitgetFuturesProvider:
    BASE = "https://api.bitget.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        pair = f"{symbol.upper()}USDT"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v2/mix/market/ticker",
                params={"productType": "USDT-FUTURES", "symbol": pair},
            )
            item = payload.get("data", [])[0]
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["lastPr"]),
                volume_24h=float(item["quoteVolume"]),
                high_24h=float(item["high24h"]),
                low_24h=float(item["low24h"]),
                change_24h=float(item["change24h"]) * 100,
                source="Bitget USDT Perpetual",
                market_type="perpetual",
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
