from app.markets.models import MarketSnapshot
from app.services.http import HttpClient
from app.markets.pairs import split_pair


class GateIOFuturesProvider:
    BASE = "https://api.gateio.ws/api/v4"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        if quote != "USDT":
            return None
        contract = f"{symbol}_{quote}"
        try:
            rows = await self.http.get_json(
                f"{self.BASE}/futures/usdt/tickers", params={"contract": contract}
            )
            item = rows[0]
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=float(item["last"]),
                volume_24h=float(item["volume_24h_quote"]),
                high_24h=float(item["high_24h"]),
                low_24h=float(item["low_24h"]),
                change_24h=float(item["change_percentage"]),
                source="Gate.io USDT Perpetual",
                market_type="perpetual",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
