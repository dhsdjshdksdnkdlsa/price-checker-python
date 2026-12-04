from app.services.http import HttpClient
from app.markets.models import MarketSnapshot


class BinanceSpotProvider:
    BASE = "https://api.binance.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        pair = f"{symbol.upper()}USDT"
        try:
            ticker = await self.http.get_json(f"{self.BASE}/api/v3/ticker/24hr",
                                               params={"symbol": pair})
            candles = await self.http.get_json(f"{self.BASE}/api/v3/klines",
                                               params={"symbol": pair, "interval": "1h", "limit": 2})
        except Exception:
            return None
        if not isinstance(ticker, dict) or not candles:
            return None
        latest = candles[-1]
        previous = candles[-2] if len(candles) > 1 else latest
        close = float(latest[4])
        open_price = float(latest[1])
        prior_close = float(previous[4])
        change_1h = ((close - prior_close) / prior_close * 100) if prior_close else None
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=float(ticker["lastPrice"]),
            volume_24h=float(ticker["quoteVolume"]),
            volume_1h=float(latest[7]),
            high_24h=float(ticker["highPrice"]),
            low_24h=float(ticker["lowPrice"]),
            change_24h=float(ticker["priceChangePercent"]),
            change_1h=change_1h,
            source="Binance",
        )
