from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class OKXFuturesProvider:
    BASE = "https://www.okx.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        inst = f"{symbol.upper()}-USDT-SWAP"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v5/market/ticker", params={"instId": inst}
            )
            item = payload.get("data", [])[0]
            candles = await self.http.get_json(
                f"{self.BASE}/api/v5/market/candles",
                params={"instId": inst, "bar": "1H", "limit": "1"},
            )
            candle = candles.get("data", [])[0]
            price, open_price = float(item["last"]), float(candle[1])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item.get("volCcy24h", 0)),
                volume_1h=float(candle[6]),
                high_24h=float(item["high24h"]),
                low_24h=float(item["low24h"]),
                change_1h=((price - open_price) / open_price * 100) if open_price else None,
                source="OKX Perpetual",
                market_type="perpetual",
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
