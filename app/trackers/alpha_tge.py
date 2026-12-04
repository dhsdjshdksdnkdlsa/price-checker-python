"""Binance Alpha TGE tracker domain models and calculations."""
from dataclasses import dataclass
from decimal import Decimal
from app.services.calculations import oversubscription, tge_allocation, refund


TGE_ADDRESS = "0x46c84F9493aCB866a8465B0EB16AE2da1E404922"


@dataclass(slots=True)
class TGE:
    token: str
    contract: str
    offering: Decimal | None = None
    target_bnb: Decimal | None = None
    raised_bnb: Decimal | None = None
    user_cap_bnb: Decimal | None = None
    token_price_bnb: Decimal | None = None
    bnb_usd: Decimal | None = None
    participants: int | None = None
    start_utc: str | None = None
    end_utc: str | None = None
    campaign_type: str | None = None

    @property
    def oversub_multiple(self) -> Decimal | None:
        return oversubscription(self.raised_bnb, self.target_bnb)

    def allocation(self, contribution: Decimal) -> Decimal | None:
        if self.offering is None or self.target_bnb is None or self.raised_bnb is None:
            return None
        return tge_allocation(contribution, self.target_bnb, self.offering, self.raised_bnb)

    def refund(self, contribution: Decimal, cost: Decimal) -> Decimal | None:
        return refund(contribution, cost)
