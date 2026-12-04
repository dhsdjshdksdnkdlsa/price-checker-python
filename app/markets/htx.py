from app.markets.models import MarketSnapshot
from app.markets.pairs import split_pair
from app.services.http import HttpClient


class HTXSpotProvider:
    BASE = "https://api.huobi.pro"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        symbol, quote = split_pair(symbol)
        pair = f"{symbol.lower()}{quote.lower()}"
        try:
            payload = await self.http.get_json(
                f"{self.BASE}/market/detail/merged", params={"symbol": pair}
            )
            tick = payload.get("tick", {})
            price, opening = float(tick["close"]), float(tick["open"])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=float(tick["vol"]),
                high_24h=float(tick["high"]),
                low_24h=float(tick["low"]),
                change_24h=((price - opening) / opening * 100) if opening else None,
                source="HTX",
                quote_asset=quote,
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
