import asyncio
import logging

from app.markets.service import MarketService
from app.storage.database import Database

logger = logging.getLogger(__name__)


class MarketListingScanner:
    """Silently refresh every supported spot catalogue and Binance Alpha tokens."""

    INTERVAL_SECONDS = 300

    def __init__(self, markets: MarketService, database: Database) -> None:
        self.markets = markets
        self.database = database
        self._database_write_lock = asyncio.Lock()

    @staticmethod
    def _nested(payload, path):
        value = payload
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        return value

    @staticmethod
    def _make(symbol, base, quote):
        if not symbol or not base or not quote:
            return None
        if str(base).upper() == str(quote).upper():
            return None
        return {
            "symbol": str(symbol).upper(),
            "base": str(base).upper(),
            "quote": str(quote).upper(),
        }

    async def _fetch_exchange(self, exchange):
        http = self.markets.http
        configs = {
            "binance": (
                "https://api.binance.com/api/v3/exchangeInfo",
                {},
                ("symbols",),
            ),
            "okx": (
                "https://www.okx.com/api/v5/public/instruments",
                {"instType": "SPOT"},
                ("data",),
            ),
            "bitget": (
                "https://api.bitget.com/api/v2/spot/public/symbols",
                {},
                ("data",),
            ),
            "bybit": (
                "https://api.bybit.com/v5/market/instruments-info",
                {"category": "spot", "limit": "1000"},
                ("result", "list"),
            ),
            "mexc": (
                "https://api.mexc.com/api/v3/exchangeInfo",
                {},
                ("symbols",),
            ),
            "gateio": (
                "https://api.gateio.ws/api/v4/spot/currency_pairs",
                {},
                (),
            ),
            "kucoin": (
                "https://api.kucoin.com/api/v2/symbols",
                {},
                ("data",),
            ),
            "kraken": (
                "https://api.kraken.com/0/public/AssetPairs",
                {},
                ("result",),
            ),
            "bingx": (
                "https://open-api.bingx.com/openApi/spot/v1/common/symbols",
                {},
                ("data", "symbols"),
            ),
            "coinbase": (
                "https://api.exchange.coinbase.com/products",
                {},
                (),
            ),
            "htx": (
                "https://api.huobi.pro/v1/common/symbols",
                {},
                ("data",),
            ),
            "upbit": (
                "https://api.upbit.com/v1/market/all",
                {"isDetails": "true"},
                (),
            ),
            "weex": (
                "https://api-spot.weex.com/api/v3/exchangeInfo",
                {},
                ("symbols",),
            ),
        }
        url, params, path = configs[exchange]
        if exchange == "bybit":
            rows = []
            cursor = None
            while True:
                page_params = dict(params)
                if cursor:
                    page_params["cursor"] = cursor
                payload = await http.get_json(url, params=page_params)
                page = self._nested(payload, ("result", "list"))
                if isinstance(page, list):
                    rows.extend(page)
                cursor = self._nested(payload, ("result", "nextPageCursor"))
                if not cursor or not page:
                    break
        else:
            payload = await http.get_json(url, params=params or None)
            rows = self._nested(payload, path) if path else payload
            if exchange == "bingx" and isinstance(payload, dict):
                data = payload.get("data")
                if isinstance(data, list):
                    rows = data

        if exchange == "kraken" and isinstance(rows, dict):
            rows = list(rows.values())
        if not isinstance(rows, list):
            return []

        result = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            item = None
            if exchange == "binance":
                if (
                    row.get("status") == "TRADING"
                    and row.get("isSpotTradingAllowed") is not False
                ):
                    item = self._make(
                        row.get("symbol"), row.get("baseAsset"), row.get("quoteAsset")
                    )
            elif exchange == "okx":
                if row.get("state") == "live":
                    item = self._make(
                        row.get("instId"), row.get("baseCcy"), row.get("quoteCcy")
                    )
            elif exchange == "bitget":
                if str(row.get("status", "")).lower() in ("online", "listed", "normal"):
                    item = self._make(
                        row.get("symbol"), row.get("baseCoin"), row.get("quoteCoin")
                    )
            elif exchange == "bybit":
                if row.get("status") == "Trading":
                    item = self._make(
                        row.get("symbol"), row.get("baseCoin"), row.get("quoteCoin")
                    )
            elif exchange == "mexc":
                if row.get("status") in (1, "1", "TRADING"):
                    item = self._make(
                        row.get("symbol"), row.get("baseAsset"), row.get("quoteAsset")
                    )
            elif exchange == "gateio":
                if row.get("trade_status") in (None, "tradable"):
                    item = self._make(row.get("id"), row.get("base"), row.get("quote"))
            elif exchange == "kucoin":
                if row.get("enableTrading") is True:
                    item = self._make(
                        row.get("symbol"), row.get("baseCurrency"), row.get("quoteCurrency")
                    )
            elif exchange == "kraken":
                if row.get("status") in (None, "online"):
                    parts = str(row.get("wsname", "")).split("/")
                    if len(parts) == 2:
                        base = "BTC" if parts[0] == "XBT" else parts[0]
                        item = self._make(
                            row.get("altname") or row.get("wsname"), base, parts[1]
                        )
            elif exchange == "bingx":
                if row.get("status") in (None, 1, "1", "TRADING"):
                    item = self._make(
                        row.get("symbol"), row.get("baseAsset"), row.get("quoteAsset")
                    )
            elif exchange == "coinbase":
                if row.get("status") == "online" and not row.get("trading_disabled"):
                    item = self._make(
                        row.get("id"), row.get("base_currency"), row.get("quote_currency")
                    )
            elif exchange == "htx":
                if str(row.get("state", "")).lower() in ("online", "1"):
                    item = self._make(
                        row.get("symbol"), row.get("base-currency"), row.get("quote-currency")
                    )
            elif exchange == "upbit":
                parts = str(row.get("market", "")).split("-", 1)
                if len(parts) == 2:
                    item = self._make(row.get("market"), parts[1], parts[0])
            elif exchange == "weex":
                if row.get("status") in (None, "TRADING", 1, "1"):
                    item = self._make(
                        row.get("symbol"), row.get("baseAsset"), row.get("quoteAsset")
                    )
            if item:
                result.append(item)
        return result

    async def _scan_exchange(self, exchange):
        try:
            listings = await self._fetch_exchange(exchange)
            if listings:
                async with self._database_write_lock:
                    await self.database.save_market_listings(exchange, "spot", listings)
                logger.info(
                    "Refreshed %s spot catalogue: %d pairs", exchange, len(listings)
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning(
                "Could not refresh %s spot catalogue", exchange, exc_info=True
            )

    async def _scan_alpha(self):
        try:
            tokens = await self.markets.alpha_provider.refresh_tokens()
            listings = [
                item
                for symbol in tokens
                if (item := self._make(symbol, symbol, "USDT")) is not None
            ]
            async with self._database_write_lock:
                await self.database.save_market_listings("binance_alpha", "alpha", listings)
            logger.info("Refreshed Binance Alpha catalogue: %d tokens", len(listings))
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("Could not refresh Binance Alpha catalogue", exc_info=True)

    async def run(self):
        exchanges = (
            "binance",
            "okx",
            "bitget",
            "bybit",
            "mexc",
            "gateio",
            "kucoin",
            "kraken",
            "bingx",
            "coinbase",
            "htx",
            "upbit",
            "weex",
        )
        while True:
            await asyncio.gather(
                *(self._scan_exchange(exchange) for exchange in exchanges),
                self._scan_alpha(),
            )
            await asyncio.sleep(self.INTERVAL_SECONDS)
