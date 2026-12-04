from app.markets.models import MarketSnapshot
from app.services.http import HttpClient
from app.markets.pairs import split_pair


class MEXCFuturesProvider:
    BASE = "https://contract.mexc.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        if quote != "USDT":
            return None
        contract = f"{symbol}_{quote}"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/api/v1/contract/ticker", params={"symbol": contract}
            )
            item = payload.get("data", {})
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["lastPrice"]),
                volume_24h=float(item["amount24"]),
                high_24h=float(item["high24Price"]),
                low_24h=float(item["low24Price"]),
                change_24h=float(item["riseFallRate"]) * 100,
                source="MEXC USDT Perpetual",
                market_type="perpetual",
                quote_asset=quote,
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
