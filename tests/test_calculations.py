from decimal import Decimal

from app.services.calculations import oversubscription, refund, reward_per_slot


def test_reward_per_slot() -> None:
    assert reward_per_slot("100000", "10000") == Decimal("10")


def test_oversubscription() -> None:
    assert oversubscription("200", "100") == Decimal("2")


def test_refund_never_negative() -> None:
    assert refund("1", "2") == Decimal("0")
