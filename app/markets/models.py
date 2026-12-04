from dataclasses import dataclass


@dataclass(slots=True)
class MarketSnapshot:
    symbol: str
    price: float | None = None
    rank: int | None = None
    volume_24h: float | None = None
    volume_1h: float | None = None
    high_24h: float | None = None
    low_24h: float | None = None
    change_24h: float | None = None
    change_1h: float | None = None
    source: str = "N/A"
    market_type: str = "spot"
    quote_asset: str = "USDT"
