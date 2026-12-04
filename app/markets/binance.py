from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient

ALLOWED_BINANCE_STOCK_TOKENS = {"TSLAB", "NVDAB", "GOOGLB", "AAPLB"}
KNOWN_STOCK_BASES = {
    "TSLA",
    "NVDA",
    "GOOGL",
    "AAPL",
    "MSFT",
    "AMZN",
    "META",
    "MSTR",
    "COIN",
    "NFLX",
    "SPY",
    "QQQ",
    "IWM",
    "TQQQ",
    "SQQQ",
}


class BinanceSpotProvider:
    BASE = "https://api.binance.com"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        if (
            symbol.endswith("B")
            and symbol[:-1] in KNOWN_STOCK_BASES
            and symbol not in ALLOWED_BINANCE_STOCK_TOKENS
        ):
            return None
        pair = f"{symbol}{quote}"
        try:
            ticker = await self.http.get_json(
                f"{self.BASE}/api/v3/ticker/24hr", params={"symbol": pair}
            )
            candles = await self.http.get_json(
                f"{self.BASE}/api/v3/klines",
                params={"symbol": pair, "interval": "1h", "limit": 2},
            )
        except Exception:
            return None
        if not isinstance(ticker, dict) or not candles:
            return None
        latest = candles[-1]
        previous = candles[-2] if len(candles) > 1 else latest
        price = float(ticker["lastPrice"])
        prior_close = float(previous[4])
        change_1h = ((price - prior_close) / prior_close * 100) if prior_close else None
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=price,
            volume_24h=float(ticker["quoteVolume"]),
            volume_1h=float(latest[7]),
            high_24h=float(ticker["highPrice"]),
            low_24h=float(ticker["lowPrice"]),
            change_24h=float(ticker["priceChangePercent"]),
            change_1h=change_1h,
            source="Binance",
            quote_asset=quote,
        )
