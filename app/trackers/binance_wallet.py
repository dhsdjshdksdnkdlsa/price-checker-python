"""Binance Wallet campaign tracker, separate from Alpha TGE lifecycle."""
from dataclasses import dataclass


BINANCE_WALLET_ADDRESS = "0x46c84F9493aCB866a8465B0EB16AE2da1E404922"
ALLOWED_CAMPAIGN_TYPES = {"PRE-ACCESS", "PRIME SALE", "IDO", "PRE-TGE", "TGE"}


@dataclass(slots=True)
class WalletCampaign:
    name: str
    campaign_type: str
    token: str | None = None
    contract: str | None = None
    allocation: str | None = None
    price: str | None = None
    target_raise: str | None = None
    user_cap: str | None = None
    points: str | None = None
    cost: str | None = None
    slots: int | None = None
    participants: int | None = None
    raised: str | None = None
    bnb_usd: str | None = None
    start_utc: str | None = None
    end_utc: str | None = None
    url: str | None = None

    def is_supported(self) -> bool:
        return self.campaign_type.upper() in ALLOWED_CAMPAIGN_TYPES
