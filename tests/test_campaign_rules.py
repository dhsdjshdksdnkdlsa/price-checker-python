from decimal import Decimal

import pytest

from app.trackers.alpha_airdrop import AlphaAirdrop, render_detection
from app.trackers.booster import RewardGroup


def test_airdrop_requires_all_fields_before_alert() -> None:
    item = AlphaAirdrop(token="ABC", network="BNB Chain")
    assert not item.ready_for_announcement()
    with pytest.raises(ValueError):
        render_detection(item)


def test_booster_group_calculates_reward() -> None:
    group = RewardGroup(reward_pool=Decimal("50000"), slots=10000)
    assert group.reward_per_slot == Decimal("5")
