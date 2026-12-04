"""Binance Alpha airdrop lifecycle validation and formatting."""

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from app.services.formatting import utc_time

REQUIRED_FIELDS = (
    "token",
    "network",
    "contract",
    "required_points",
    "cost",
    "campaign_type",
    "total_slots",
    "start_utc",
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
    end_utc: str | None = None
    postponed: bool = False

    def ready_for_announcement(self) -> bool:
        if not all(
            getattr(self, field) not in (None, "", "TBA", "N/A", "UNKNOWN")
            for field in REQUIRED_FIELDS
        ):
            return False
        if str(self.campaign_type).upper() not in {"FSFC", "PRIORITY"}:
            return False
        if not re.fullmatch(r"0x[a-fA-F0-9]{40}", str(self.contract or "")):
            return False
        try:
            points = int(str(self.required_points).replace(",", ""))
            slots = int(str(self.total_slots).replace(",", ""))
            start = datetime.fromisoformat(str(self.start_utc).replace("Z", "+00:00"))
            if points < 0 or slots <= 0:
                return False
            return start.tzinfo is not None
        except (TypeError, ValueError):
            return False


def _campaign_details(item: AlphaAirdrop) -> str:
    return (
        f"🪙 Token: {item.token}\n🌐 Network: {item.network}\n"
        f"📄 Contract: {item.contract}\n"
        f"🎯 Required Alpha Points: {item.required_points}\n💰 Cost: {item.cost}\n"
        f"📋 Type: {item.campaign_type}\n🎟 Total Slots: {item.total_slots}\n"
        f"⏰ Airdrop Start: {utc_time(item.start_utc)}"
    )


def render_detection(item: AlphaAirdrop) -> str:
    if not item.ready_for_announcement():
        raise ValueError("Cannot announce an Alpha airdrop until all required fields are verified")
    return "🆕 NEW airdrop detect\n\n━━━━━━━━━━━━━━━━━━━━\n\n" + _campaign_details(item)


def render_reminder(item: AlphaAirdrop) -> str:
    if not item.ready_for_announcement():
        raise ValueError("Cannot remind about an unverified Alpha airdrop")
    claimed = item.claimed_percent if item.claimed_percent is not None else 0
    return (
        "⏰ BINANCE ALPHA AIRDROP REMINDER\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{_campaign_details(item)}\n⏳ Claim starts in 5 minutes\n"
        f"📊 Claimed: {claimed:g}%"
    )


def render_postponed(item: AlphaAirdrop) -> str:
    return (
        "⏸️ ALPHA AIRDROP POSTPONED\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token or 'N/A'}\n"
        f"🌐 Network: {item.network or 'N/A'}\n"
        f"📄 Contract: {item.contract or 'N/A'}\n"
        "🆕 New Start: TBA\n"
        "📋 Status: Postponed"
    )


def render_postponed_time_update(item: AlphaAirdrop) -> str:
    return (
        "⏸️ ALPHA AIRDROP POSTPONED\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token or 'N/A'}\n"
        f"🌐 Network: {item.network or 'N/A'}\n"
        f"📄 Contract: {item.contract or 'N/A'}\n"
        f"🆕 New Start: {utc_time(item.start_utc)}\n"
        "📋 Status: Postponed"
    )


def render_completion(item: AlphaAirdrop) -> str:
    return (
        "🏁 ALPHA AIRDROP COMPLETED\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token or 'N/A'}\n"
        f"🌐 Network: {item.network or 'N/A'}\n"
        f"📄 Contract: {item.contract or 'N/A'}\n"
        "📊 Claimed: 100%\n\n"
        f"🏁 End Time: {utc_time(item.end_utc or datetime.now(UTC).isoformat())}"
    )


def render_points_reduced(
    item: AlphaAirdrop, reduction: int, new_points: int, timestamp_utc: str
) -> str:
    return (
        "⏸️ AIRDROP points decreased\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token or 'N/A'}\n🌐 Network: {item.network or 'N/A'}\n"
        f"📄 Contract: {item.contract or 'N/A'}\n📉 Points reduce: {reduction}\n"
        f"🎯 New points requirements: {new_points}\n💰 Cost: {item.cost or 'N/A'}\n"
        f"⏰ Time: {timestamp_utc}"
    )


def render_active(item: AlphaAirdrop) -> str:
    claimed = item.claimed_percent if item.claimed_percent is not None else "N/A"
    return (
        "🔍 ALPHA Airdrop\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {item.token or 'N/A'}\n🌐 Network: {item.network or 'N/A'}\n"
        f"📄 Contract: {item.contract or 'N/A'}\n"
        f"🎯 Points Requirements: {item.required_points or 'N/A'}\n"
        f"💰 Cost: {item.cost or 'N/A'}\n📊 Claimed: {claimed}%"
    )


def render_token_detected(item: AlphaAirdrop) -> str | None:
    if not item.contract or not re.fullmatch(r"0x[a-fA-F0-9]{40}", item.contract):
        return None
    return (
        "🔍 ALPHA TOKEN DETECTED\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🪙 Token: {html.escape(item.token or 'N/A')}\n"
        f"🌐 Network: {html.escape(item.network or 'N/A')}\n"
        f"📄 Contract: <code>{html.escape(item.contract)}</code>"
    )
