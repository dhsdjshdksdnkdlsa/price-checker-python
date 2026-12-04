from app.markets.models import MarketSnapshot
from app.services.http import HttpClient


class BinanceAlphaProvider:
    BASE = "https://www.binance.com"
    TOKEN_LIST = "/bapi/defi/v1/public/wallet-direct/buw/wallet/cex/alpha/all/token/list"
    TICKER = "/bapi/defi/v1/public/alpha-trade/ticker"
    KLINES = "/bapi/defi/v1/public/alpha-trade/klines"

    def __init__(self, http: HttpClient) -> None:
        self.http = http
        self._tokens: dict[str, str] | None = None

    @staticmethod
    def _find_token_rows(payload: object) -> list[dict]:
        if isinstance(payload, list):
            return [x for x in payload if isinstance(x, dict)]
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
            if isinstance(data, dict):
                for key in ("tokens", "list", "rows"):
                    rows = data.get(key)
                    if isinstance(rows, list):
                        return [x for x in rows if isinstance(x, dict)]
        return []

    async def _load_tokens(self, force_refresh: bool = False) -> dict[str, str]:
        if self._tokens is None or force_refresh:
            payload = await self.http.get_json(f"{self.BASE}{self.TOKEN_LIST}")
            tokens: dict[str, str] = {}
            for row in self._find_token_rows(payload):
                symbol = str(row.get("symbol") or row.get("tokenSymbol") or "").upper()
                token_id = row.get("alphaId", row.get("tokenId", row.get("id")))
                if symbol and token_id is not None:
                    tokens[symbol] = str(token_id)
            if tokens:
                self._tokens = tokens
        return self._tokens or {}

    async def refresh_tokens(self) -> dict[str, str]:
        """Refresh the public Alpha catalogue; retain the last good snapshot on errors."""
        return await self._load_tokens(force_refresh=True)

    async def lookup(self, symbol: str) -> MarketSnapshot | None:
        token_id = (await self._load_tokens()).get(symbol.upper())
        if token_id is None:
            return None
        # Binance token-list alphaId is commonly already prefixed, e.g. ALPHA_175.
        # Do not construct the invalid ALPHA_ALPHA_175USDT pair.
        token_id = str(token_id)
        alpha_symbol = token_id if token_id.startswith("ALPHA_") else f"ALPHA_{token_id}"
        pair = f"{alpha_symbol}USDT"
        ticker_payload = await self.http.get_json(
            f"{self.BASE}{self.TICKER}", params={"symbol": pair}
        )
        ticker = ticker_payload.get("data", ticker_payload)
        if not isinstance(ticker, dict) or not ticker.get("lastPrice"):
            return None
        candles_payload = await self.http.get_json(
            f"{self.BASE}{self.KLINES}",
            params={"symbol": pair, "interval": "1h", "limit": 2},
        )
        candles = candles_payload.get("data", candles_payload)
        if not isinstance(candles, list) or not candles:
            return None
        latest = candles[-1]
        previous = candles[-2] if len(candles) > 1 else latest
        price = float(ticker["lastPrice"])
        previous_close = float(previous[4])
        change_1h = (price - previous_close) / previous_close * 100 if previous_close else None
        volume_1h = float(latest[7]) if len(latest) > 7 else None
        return MarketSnapshot(
            symbol=symbol.upper(),
            price=price,
            volume_24h=float(ticker.get("quoteVolume", 0) or 0),
            volume_1h=volume_1h,
            high_24h=float(ticker["highPrice"]),
            low_24h=float(ticker["lowPrice"]),
            change_24h=float(ticker["priceChangePercent"]),
            change_1h=change_1h,
            source="Binance Alpha",
        )
