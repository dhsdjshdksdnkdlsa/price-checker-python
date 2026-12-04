from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.trackers.alpha_tge_source import TGE_ADDRESS, AlphaTgeCampaignParser


class FakeLifecycle:
    def __init__(self):
        self.items = []

    async def ingest(self, campaign_id, tge, status, notify=True):
        self.items.append((campaign_id, tge, status, notify))
        return True


class FakeMarket:
    async def spot(self, symbol):
        assert symbol == "BNB"
        return SimpleNamespace(price=600.0)


def _campaign():
    start = datetime.now(UTC) + timedelta(hours=1)
    end = start + timedelta(hours=2)
    return {
        "campaignId": "alpha-tge-1",
        "tgeAddress": TGE_ADDRESS,
        "tokenSymbol": "EXM",
        "tokenAddress": "0x" + "a" * 40,
        "totalAllocation": "1000000 EXM",
        "tokenPrice": "0.01 BNB",
        "targetRaise": "100 BNB",
        "totalRaised": "0 BNB",
        "userCap": "5 BNB",
        "requiredAlphaPoints": "200",
        "cost": "1 BNB",
        "totalSlots": "1000",
        "totalParticipants": "50",
        "startTime": start.isoformat(),
        "endTime": end.isoformat(),
        "tgeType": "FSFC",
        "status": "upcoming",
    }


@pytest.mark.asyncio
async def test_alpha_tge_parser_requires_watched_address_and_ingests_campaign():
    lifecycle = FakeLifecycle()
    parser = AlphaTgeCampaignParser(None, lifecycle, FakeMarket())
    payload = {"data": {"campaigns": [_campaign()]}}
    count = await parser.process_response("https://api.pancakeswap.finance/campaigns", payload)

    assert count == 1
    assert len(lifecycle.items) == 1
    campaign_id, tge, status, notify = lifecycle.items[0]
    assert campaign_id == "alpha-tge-1"
    assert tge.token == "EXM"
    assert tge.contract == "0x" + "a" * 40
    assert tge.bnb_usd == 600
    assert tge.campaign_type == "FSFC"
    assert status == "upcoming"
    assert notify is True


@pytest.mark.asyncio
async def test_alpha_tge_parser_rejects_unmatched_campaign():
    lifecycle = FakeLifecycle()
    parser = AlphaTgeCampaignParser(None, lifecycle, FakeMarket())
    campaign = _campaign()
    campaign["tgeAddress"] = "0x" + "b" * 40
    count = await parser.process_response("https://api.pancakeswap.finance/campaigns", campaign)

    assert count == 0
    assert lifecycle.items == []
