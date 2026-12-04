from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.trackers.alpha_tge_source import TGE_ADDRESS, AlphaTgeCampaignParser, _decimal, _status


def test_decimal_parser_preserves_fractional_and_thousands_values():
    assert _decimal("0.00038971 BNB") == Decimal("0.00038971")
    assert _decimal("7,794.13 BNB") == Decimal("7794.13")
    assert _decimal("20,000,000 EXM") == Decimal("20000000")
    assert _decimal("unknown") is None


def test_schedule_overrides_stale_api_status():
    start = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    end = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    assert _status("active", start, end) == "upcoming"


class _Lifecycle:
    def __init__(self):
        self.items = []

    async def ingest(self, campaign_id, tge, status, notify=True):
        self.items.append((campaign_id, tge, status, notify))
        return True


class _UnavailableMarket:
    async def spot(self, symbol):
        raise RuntimeError("temporary provider outage")


@pytest.mark.asyncio
async def test_campaign_is_not_lost_when_bnb_price_lookup_fails():
    lifecycle = _Lifecycle()
    parser = AlphaTgeCampaignParser(None, lifecycle, _UnavailableMarket())
    start = datetime.now(UTC) + timedelta(hours=1)
    end = start + timedelta(hours=2)
    payload = {
        "campaignId": "price-outage-tge",
        "tgeAddress": TGE_ADDRESS,
        "tokenSymbol": "EXM",
        "tokenAddress": "0x" + "a" * 40,
        "totalAllocation": "20,000,000 EXM",
        "tokenPrice": "0.00038971 BNB",
        "targetRaise": "7,794.13 BNB",
        "totalRaised": "0 BNB",
        "userCap": "6 BNB",
        "requiredAlphaPoints": "200",
        "totalSlots": "100000",
        "totalParticipants": "50000",
        "startTime": start.isoformat(),
        "endTime": end.isoformat(),
        "tgeType": "FSFC",
        "status": "upcoming",
    }
    assert await parser.process_response("https://example.com/api", payload) == 1
    assert len(lifecycle.items) == 1
    tge = lifecycle.items[0][1]
    assert tge.token_price_bnb == Decimal("0.00038971")
    assert tge.target_bnb == Decimal("7794.13")
    assert tge.bnb_usd is None
