from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class CoinMarketCapProvider:
    BASE = "https://pro-api.coinmarketcap.com"

    def __init__(self, http: HttpClient, api_key: str) -> None:
        self.http = http
        self.api_key = api_key

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        if not self.api_key:
            return None
        payload = await self.http.get_json(
            f"{self.BASE}/v1/cryptocurrency/quotes/latest",
            params={"symbol": symbol.upper(), "convert": "USD"},
            headers={"X-CMC_PRO_API_KEY": self.api_key},
        )
        rows = payload.get("data", {}).get(symbol.upper(), [])
        if isinstance(rows, dict):
            rows = [rows]
        if not rows:
            return None
        item = rows[0]
        quote = item.get("quote", {}).get("USD", {})
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=quote.get("price"),
            rank=item.get("cmc_rank"),
            volume_24h=quote.get("volume_24h"),
            change_24h=quote.get("percent_change_24h"),
            change_1h=quote.get("percent_change_1h"),
            source="CoinMarketCap",
        )
