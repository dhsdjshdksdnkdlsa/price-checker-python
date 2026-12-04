from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class BybitFuturesProvider:
    BASE = "https://api.bybit.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        if quote not in {"USDT", "USDC"}:
            return None
        pair = f"{symbol}{quote}"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/v5/market/tickers",
                params={"category": "linear", "symbol": pair},
            )
            item = payload.get("result", {}).get("list", [])[0]
            price, previous = float(item["lastPrice"]), float(item["prevPrice1h"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item["turnover24h"]),
                high_24h=float(item["highPrice24h"]),
                low_24h=float(item["lowPrice24h"]),
                change_24h=float(item["price24hPcnt"]) * 100,
                change_1h=((price - previous) / previous * 100) if previous else None,
                source=f"Bybit {quote} Perpetual",
                market_type="perpetual",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
