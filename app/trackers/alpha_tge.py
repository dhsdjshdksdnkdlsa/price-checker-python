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
    slots: int | None = None
    start_utc: str | None = None
    end_utc: str | None = None
    campaign_type: str | None = None
    required_points: int | None = None
    cost: Decimal | None = None

    @property
    def oversub_multiple(self) -> Decimal | None:
        return oversubscription(self.raised_bnb, self.target_bnb)

    def allocation(self, contribution: Decimal) -> Decimal | None:
        if self.token_price_bnb is None or self.token_price_bnb <= 0:
            return None
        is_oversubscribed = (
            (self.oversub_multiple is not None and self.oversub_multiple > 1)
            or bool(self.campaign_type and "OVER" in self.campaign_type.upper())
        )
        if is_oversubscribed:
            if self.offering is None or self.target_bnb is None or self.raised_bnb is None:
                return None
            return tge_allocation(
                contribution, self.target_bnb, self.offering, self.raised_bnb
            )
        return contribution / self.token_price_bnb

    def financials(self, contribution: Decimal) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
        allocation = self.allocation(contribution)
        if allocation is None or self.token_price_bnb is None:
            return allocation, None, None
        actual_cost = allocation * self.token_price_bnb
        return allocation, actual_cost, refund(contribution, actual_cost)
