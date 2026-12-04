from app.markets.models import MarketSnapshot
from app.services.http import HttpClient
from app.markets.pairs import split_pair


class BinanceFuturesProvider:
    BASE = "https://fapi.binance.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol}{quote}"
        try:
            ticker = await self.http.get_json(
                f"{self.BASE}/fapi/v1/ticker/24hr", params={"symbol": pair}
            )
            candles = await self.http.get_json(
                f"{self.BASE}/fapi/v1/klines",
                params={"symbol": pair, "interval": "1h", "limit": 1},
            )
            candle = candles[-1]
            price, open_price = float(ticker["lastPrice"]), float(candle[1])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(ticker["quoteVolume"]),
                volume_1h=float(candle[7]),
                high_24h=float(ticker["highPrice"]),
                low_24h=float(ticker["lowPrice"]),
                change_24h=float(ticker["priceChangePercent"]),
                change_1h=((price - open_price) / open_price * 100) if open_price else None,
                source="Binance USDⓈ-M Perpetual",
                market_type="perpetual",
                quote_asset=quote,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        except Exception:
            return None
