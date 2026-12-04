import re


def split_pair(value: str, quote: str = "USDT") -> tuple[str, str]:
    raw = value.strip().upper().replace("-", "/").replace("_", "/").replace(" ", "/")
    if "/" in raw:
        parts = [part for part in raw.split("/") if part]
        if len(parts) != 2:
            raise ValueError("Use BASE/QUOTE, for example BTC/USDC")
        base, quote_asset = parts
    else:
        base, quote_asset = raw, quote.upper()
    if not re.fullmatch(r"[A-Z0-9]{2,20}", base) or not re.fullmatch(
        r"[A-Z0-9]{2,12}", quote_asset
    ):
        raise ValueError("Invalid trading pair")
    if base == quote_asset:
        raise ValueError("Base and quote assets must be different")
    return base, quote_asset


def pair_symbol(base: str, quote: str) -> str:
    return f"{base.upper()}/{quote.upper()}"
