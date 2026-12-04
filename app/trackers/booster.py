"""Binance Booster campaign models and reward calculations."""

from dataclasses import dataclass, field
from decimal import Decimal

from app.services.calculations import reward_per_slot

BOOSTER_ADDRESS = "0x317Cd61fa24e2E4068b4C47Bd58D5fC9f4E7A12b"


@dataclass(slots=True)
class RewardGroup:
    task_names: list[str] = field(default_factory=list)
    reward_pool: Decimal | None = None
    slots: int | None = None
    reward_currency: str = "USDC"
    winner_count: int | None = None
    random_winners: bool = False
    tier_label: str | None = None
    eligibility: str | None = None

    @property
    def reward_per_slot(self) -> Decimal | None:
        if self.random_winners:
            denominator = self.winner_count
        else:
            denominator = self.slots
        if self.reward_pool is None or denominator is None or denominator <= 0:
            return None
        return reward_per_slot(self.reward_pool, denominator)


@dataclass(slots=True)
class BoosterCampaign:
    name: str
    reward_pool: str | None = None
    alpha_points: str | None = None
    cost: str | None = None
    tasks: list[str] = field(default_factory=list)
    reward_groups: list[RewardGroup] = field(default_factory=list)
    starts_utc: str | None = None
    ends_utc: str | None = None
    url: str | None = None
    live_verified: bool = False
    usdc_usd: Decimal | None = None
