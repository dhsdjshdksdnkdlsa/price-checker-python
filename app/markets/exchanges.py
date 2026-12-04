"""Exchange adapters.

Exchange priority is centralized here. Individual adapters are enabled only after
their public endpoint schemas and symbol rules have been validated in integration tests.
"""

SPOT_PRIORITY = (
    "binance_alpha",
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
    "coingecko",
    "coinmarketcap",
    "coinpaprika",
)

FUTURES_PRIORITY = (
    "binance",
    "okx",
    "bitget",
    "bybit",
    "mexc",
    "gateio",
    "kucoin",
    "kraken",
    "bingx",
)

BINANCE_STOCK_SYMBOLS = {"TSLAB", "NVDAB", "GOOGLB", "AAPLB"}
