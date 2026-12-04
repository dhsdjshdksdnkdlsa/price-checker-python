from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class BitgetSpotProvider:
    BASE = "https://api.bitget.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol}{quote}"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v2/spot/market/tickers", params={"symbol": pair}
            )
            item = payload.get("data", [])[0]
            price = float(item["lastPr"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item["quoteVolume"]),
                high_24h=float(item["high24h"]),
                low_24h=float(item["low24h"]),
                change_24h=float(item["change24h"]) * 100,
                source="Bitget",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
