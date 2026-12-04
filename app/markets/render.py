from app.markets.models import MarketSnapshot
from app.services.formatting import change, money


def render_market(
    snapshot: MarketSnapshot, quantity: float | None = None, include_rank: bool = False
) -> str:
    heading = f"🪙 {snapshot.symbol} / USDT"
    if include_rank:
        rank = f"Rank #{snapshot.rank}" if snapshot.rank else "Rank N/A"
        heading = f"{heading}  {rank}"
    lines = [
        heading,
        "",
        f"💵 1 {snapshot.symbol} : {money(snapshot.price)}",
    ]
    if quantity is not None and snapshot.price is not None:
        lines += [
            f"💰 {quantity:g} {snapshot.symbol} : {money(snapshot.price * quantity)}",
        ]
    lines += [
        "",
        "📊 MARKET STATISTICS",
        f"📈 24h Volume: {money(snapshot.volume_24h)}",
        f"⏱ 1h Volume: {money(snapshot.volume_1h)}",
        f"🔺 24h ATH: {money(snapshot.high_24h)}",
        f"🔻 24h ATL: {money(snapshot.low_24h)}",
        f"📊 24h Change: {change(snapshot.change_24h)}",
        f"⚡ 1h Change: {change(snapshot.change_1h)}",
        "",
        f"🔎 Source: {snapshot.source}",
    ]
    return "\n".join(lines)
