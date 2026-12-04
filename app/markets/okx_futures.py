from app.markets.models import MarketSnapshot
from app.services.http import HttpClient
from app.markets.pairs import split_pair


class OKXFuturesProvider:
    BASE = "https://www.okx.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        inst = f"{symbol}-{quote}-SWAP"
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
            price = float(item["last"])
            open_1h = float(candle[1])
            open_24h = float(item["open24h"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item.get("volCcy24h", 0)),
                volume_1h=float(candle[6]),
                high_24h=float(item["high24h"]),
                low_24h=float(item["low24h"]),
                change_24h=((price - open_24h) / open_24h * 100)
                if open_24h
                else None,
                change_1h=((price - open_1h) / open_1h * 100) if open_1h else None,
                source="OKX Perpetual",
                market_type="perpetual",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
