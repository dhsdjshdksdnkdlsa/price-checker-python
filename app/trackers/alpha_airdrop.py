"""Binance Alpha airdrop lifecycle validation and formatting."""
from dataclasses import dataclass


REQUIRED_FIELDS = (
    "token", "network", "required_points", "cost", "campaign_type", "total_slots", "start_utc"
)


@dataclass(slots=True)
class AlphaAirdrop:
    token: str | None = None
    network: str | None = None
    required_points: str | None = None
    cost: str | None = None
    campaign_type: str | None = None
    total_slots: str | None = None
    start_utc: str | None = None
    contract: str | None = None
    claimed_percent: float | None = None

    def ready_for_announcement(self) -> bool:
        return all(getattr(self, field) not in (None, "", "TBA", "N/A") for field in REQUIRED_FIELDS)


def render_detection(item: AlphaAirdrop) -> str:
    if not item.ready_for_announcement():
        raise ValueError("Cannot announce an Alpha airdrop until all required fields are verified")
    return (
        "🆕 NEW airdrop detect\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token}\n🌐 Network: {item.network}\n"
        f"🎯 Required Alpha Points: {item.required_points}\n💰 Cost: {item.cost}\n"
        f"📋 Type: {item.campaign_type}\n🎟 Total Slots: {item.total_slots}\n"
        f"⏰ Airdrop Start: {item.start_utc}"
    )


def render_active(item: AlphaAirdrop) -> str:
    return (
        "🔍 ALPHA Airdrop\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token or 'N/A'}\n📄 Contract: {item.contract or 'N/A'}\n"
        f"🎯 Points Requirements: {item.required_points or 'N/A'}\n"
        f"💰 Cost: {item.cost or 'N/A'}\n"
        f"📊 Claimed: {item.claimed_percent if item.claimed_percent is not None else 'N/A'}%"
    )
