import re

# Longest quote first so concatenated symbols such as USDCUSDT and SOLUSD1
# are split without confusing a quote asset with part of the base symbol.
KNOWN_QUOTE_ASSETS = (
    "USDT",
    "USD",
    "USDC",
    "USD1",
    "FDUSD",
    "TUSD",
    "USDE",
    "USDS",
    "BUSD",
    "USDP",
    "DAI",
    "EUR",
    "GBP",
    "TRY",
    "BRL",
    "AUD",
    "BIDR",
    "IDRT",
    "RUB",
    "UAH",
    "ZAR",
    "BTC",
    "ETH",
    "BNB",
    "XRP",
    "TRX",
    "SOL",
    "DOGE",
    "JPY",
    "KRW",
)


def split_pair(value: str, quote: str = "USDT") -> tuple[str, str]:
    raw = value.strip().upper().replace("-", "/").replace("_", "/").replace(" ", "/")
    if "/" in raw:
        parts = [part for part in raw.split("/") if part]
        if len(parts) != 2:
            raise ValueError("Use BASE/QUOTE, for example BTC/USDC")
        base, quote_asset = parts
    else:
        base, quote_asset = raw, quote.upper()
        for known_quote in KNOWN_QUOTE_ASSETS:
            if raw.endswith(known_quote) and len(raw) > len(known_quote):
                base, quote_asset = raw[: -len(known_quote)], known_quote
                break
    if not re.fullmatch(r"[A-Z0-9]{2,20}", base) or not re.fullmatch(
        r"[A-Z0-9]{2,12}", quote_asset
    ):
        raise ValueError("Invalid trading pair")
    if base == quote_asset:
        raise ValueError("Base and quote assets must be different")
    return base, quote_asset


def pair_symbol(base: str, quote: str) -> str:
    return f"{base.upper()}/{quote.upper()}"
