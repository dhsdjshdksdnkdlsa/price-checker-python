from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from app.services.calculations import divide, refund


@dataclass(slots=True)
class TGEAllocation:
    contribution_bnb: Decimal
    token_allocation: Decimal | None
    cost_bnb: Decimal | None
    refund_bnb: Decimal | None


def calculate_tge_allocation(
    contribution_bnb: Decimal,
    offering_tokens: Decimal | None,
    total_raised_bnb: Decimal | None,
    token_price_bnb: Decimal | None,
) -> TGEAllocation:
    if (offering_tokens is None or total_raised_bnb is None
            or token_price_bnb is None or total_raised_bnb <= 0
            or token_price_bnb <= 0):
        return TGEAllocation(contribution_bnb, None, None, None)
    tokens = contribution_bnb / total_raised_bnb * offering_tokens
    cost = tokens * token_price_bnb
    returned = refund(contribution_bnb, cost)
    return TGEAllocation(
        contribution_bnb, tokens, cost, returned
    )


def booster_reward_per_winner(pool: Decimal | None,
                              winners: int | None) -> Decimal | None:
    if pool is None or winners is None or winners <= 0:
        return None
    return divide(pool, winners)


def booster_total_allocation(reward_per_winner: Decimal | None,
                             winners: int | None) -> Decimal | None:
    if reward_per_winner is None or winners is None or winners < 0:
        return None
    return reward_per_winner * winners


def remaining_quota(total_quota: int | None, allocated_winners: int | None) -> int | None:
    if total_quota is None or allocated_winners is None:
        return None
    return max(0, total_quota - allocated_winners)


def countdown(end_time: str | None, now: datetime | None = None) -> str:
    if not end_time:
        return "N/A"
    try:
        end = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
    except ValueError:
        return "N/A"
    current = now or datetime.now(timezone.utc)
    seconds = max(0, int((end - current).total_seconds()))
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    return f"{hours}h {minutes}m {secs}s"
