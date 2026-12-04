from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class GateIOSpotProvider:
    BASE = "https://api.gateio.ws/api/v4"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol}_{quote}"
        try:
            rows = await self.http.get_json(
                f"{self.BASE}/spot/tickers", params={"currency_pair": pair}
            )
            item = rows[0]
            candles = await self.http.get_json(
                f"{self.BASE}/spot/candlesticks",
                params={"currency_pair": pair, "interval": "1h", "limit": 1},
            )
            candle = candles[0]
            price, open_price = float(item["last"]), float(candle[5])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(item["quote_volume"]),
                volume_1h=float(candle[quote_volume_index()]),
                high_24h=float(item["high_24h"]),
                low_24h=float(item["low_24h"]),
                change_24h=float(item["change_percentage"]),
                change_1h=((price - open_price) / open_price * 100) if open_price else None,
                source="Gate.io",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None


def quote_volume_index() -> int:
    # Gate candle format: [timestamp, quote_volume, close, high, low, open, base_volume]
    return 1
