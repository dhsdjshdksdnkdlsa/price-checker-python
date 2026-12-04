"""Binance/OKX announcement scanner integration point.

Each exchange is intended to run in its own supervised task. Endpoint discovery and
classification must be validated against current official APIs before enabling alerts.
"""

from dataclasses import dataclass


@dataclass(slots=True)
class Announcement:
    exchange: str
    title: str
    url: str
    published_at: str
    campaign: bool = False


def announcement_heading(item: Announcement) -> str:
    exchange = item.exchange.upper()
    kind = "NEW " + exchange + (" CAMPAIGN" if item.campaign else " ANNOUNCEMENT")
    icon = "🆕" if item.campaign else "📢"
    return f"{icon} {kind}"
