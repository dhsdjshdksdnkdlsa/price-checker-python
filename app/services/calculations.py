from decimal import Decimal, InvalidOperation, ROUND_DOWN


def dec(value: object) -> Decimal | None:
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def divide(numerator: object, denominator: object) -> Decimal | None:
    a, b = dec(numerator), dec(denominator)
    if a is None or b is None or b == 0:
        return None
    return a / b


def oversubscription(raised: object, target: object) -> Decimal | None:
    return divide(raised, target)


def reward_per_slot(pool: object, slots: object) -> Decimal | None:
    return divide(pool, slots)


def tge_allocation(contribution: object, target_raise: object,
                   offering: object, raised: object) -> Decimal | None:
    """Pro-rata illustrative allocation; use only when campaign terms confirm this rule."""
    contribution_d, target_d = dec(contribution), dec(target_raise)
    offering_d, raised_d = dec(offering), dec(raised)
    if None in (contribution_d, target_d, offering_d, raised_d):
        return None
    if target_d <= 0 or raised_d <= 0:
        return None
    effective_pool = min(target_d, raised_d)
    return (contribution_d / raised_d) * offering_d if effective_pool else None


def refund(contribution: object, cost: object) -> Decimal | None:
    contribution_d, cost_d = dec(contribution), dec(cost)
    if contribution_d is None or cost_d is None:
        return None
    return max(Decimal("0"), contribution_d - cost_d)
