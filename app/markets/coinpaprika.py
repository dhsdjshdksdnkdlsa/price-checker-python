from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class CoinPaprikaProvider:
    BASE = "https://api.coinpaprika.com/v1"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        payload = await self.http.get_json(
            f"{self.BASE}/search/",
            params={"q": symbol.upper(), "c": "currencies", "limit": "20"},
        )
        currencies = payload.get("currencies", []) if isinstance(payload, dict) else []
        matches = [
            row for row in currencies if str(row.get("symbol", "")).upper() == symbol.upper()
        ]
        if not matches:
            return None
        ticker = await self.http.get_json(
            f"{self.BASE}/tickers/{matches[0]['id']}", params={"quotes": "USD"}
        )
        quote = ticker.get("quotes", {}).get("USD", {})
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=quote.get("price"),
            rank=ticker.get("rank"),
            volume_24h=quote.get("volume_24h"),
            change_24h=quote.get("percent_change_24h"),
            change_1h=quote.get("percent_change_1h"),
            source="CoinPaprika",
        )
