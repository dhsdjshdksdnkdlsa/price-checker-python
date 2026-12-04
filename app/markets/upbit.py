from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class UpbitSpotProvider:
    BASE = "https://api.upbit.com/v1"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        market = f"{quote}-{symbol}"
        try:
            payload = await self.http.get_json(f"{self.BASE}/ticker", params={"markets": market})
            item = payload[0]
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["trade_price"]),
                volume_24h=float(item["acc_trade_price_24h"]),
                high_24h=float(item["high_price"]),
                low_24h=float(item["low_price"]),
                change_24h=float(item["signed_change_rate"]) * 100,
                source="Upbit",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
