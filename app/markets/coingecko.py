from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class CoinGeckoProvider:
    BASE = "https://api.coingecko.com/api/v3"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        rows = await self.http.get_json(f"{self.BASE}/search", params={"query": symbol})
        coins = rows.get("coins", []) if isinstance(rows, dict) else []
        matches = [c for c in coins if c.get("symbol", "").upper() == symbol.upper()]
        if not matches:
            return None
        coin = matches[0]
        coin_id = coin.get("id")
        data = await self.http.get_json(
            f"{self.BASE}/coins/markets",
            params={"vs_currency": "usd", "ids": coin_id, "price_change_percentage": "1h,24h"},
        )
        if not data:
            return None
        item = data[0]
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=item.get("current_price"),
            rank=item.get("market_cap_rank"),
            volume_24h=item.get("total_volume"),
            high_24h=item.get("high_24h"),
            low_24h=item.get("low_24h"),
            change_24h=item.get("price_change_percentage_24h"),
            change_1h=item.get("price_change_percentage_1h_in_currency"),
            source="CoinGecko",
        )

    async def price_by_contract(
        self, contract: str, platform: str = "binance-smart-chain"
    ) -> float | None:
        payload = await self.http.get_json(
            f"{self.BASE}/coins/{platform}/contract/{contract.lower()}",
            params={
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
            },
        )
        market = payload.get("market_data", {}) if isinstance(payload, dict) else {}
        current = market.get("current_price", {})
        value = current.get("usd") if isinstance(current, dict) else None
        return float(value) if value is not None else None
