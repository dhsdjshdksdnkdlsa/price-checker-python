from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class KrakenSpotProvider:
    BASE = "https://api.kraken.com/0/public"

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        base = "XBT" if symbol.upper() == "BTC" else symbol.upper()
        pair = f"{base}USDT"
        try:
            payload = await self.http.get_json(f"{self.BASE}/Ticker", params={"pair": pair})
            results = payload.get("result", {})
            if not results:
                return None
            item = next(iter(results.values()))
            price, opening = float(item["c"][0]), float(item["o"])
            volume = float(item["v"][1])
            return MarketSnapshot(
                symbol=symbol.upper(),
                price=price,
                volume_24h=volume * price,
                high_24h=float(item["h"][1]),
                low_24h=float(item["l"][1]),
                change_24h=((price - opening) / opening * 100) if opening else None,
                source="Kraken",
            )
        except (KeyError, TypeError, ValueError):
            return None
        except Exception:
            return None
