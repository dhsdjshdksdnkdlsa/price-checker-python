from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class KrakenFuturesProvider:
    BASE = "https://futures.kraken.com/derivatives/api/v3/tickers"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        if quote not in {"USD", "USDT"}:
            return None
        # Kraken perpetual futures use USD, including the bot's default USDT pair.
        quote = "USD"
        base = "XBT" if symbol == "BTC" else symbol
        contract = f"PF_{base}{quote}"
        payload = await self.http.get_json(self.BASE)
        tickers = payload.get("tickers", []) if isinstance(payload, dict) else []
        item = next((row for row in tickers if row.get("symbol") == contract), None)
        if item is None:
            return None
        price = item.get("last") or item.get("markPrice")
        if price is None:
            return None
        volume = item.get("vol24h")
        try:
            quote_volume = float(volume) * float(price) if volume is not None else None
        except (TypeError, ValueError):
            quote_volume = None
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=float(price),
            volume_24h=quote_volume,
            high_24h=float(item["high"]) if item.get("high") is not None else None,
            low_24h=float(item["low"]) if item.get("low") is not None else None,
            change_24h=float(item["change24h"]) if item.get("change24h") is not None else None,
            source="Kraken Futures",
            market_type="futures",
            quote_asset=quote,
        )
