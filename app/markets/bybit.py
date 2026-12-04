from app.markets.models import MarketSnapshot
from app.services.http import HttpClient
from app.markets.pairs import split_pair


class BybitSpotProvider:
    BASE = "https://api.bybit.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol}{quote}"
        try:
            result = await self.http.get_json(
                f"{self.BASE}/v5/market/tickers",
                params={"category": "spot", "symbol": pair},
            )
            item = result.get("result", {}).get("list", [])[0]
            price, open_price = float(item["lastPrice"]), float(item["prevPrice1h"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item["turnover24h"]),
                high_24h=float(item["highPrice24h"]),
                low_24h=float(item["lowPrice24h"]),
                change_24h=float(item["price24hPcnt"]) * 100,
                change_1h=((price - open_price) / open_price * 100) if open_price else None,
                source="Bybit",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
