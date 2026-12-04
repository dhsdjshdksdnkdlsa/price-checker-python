from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.storage.database import Database
from app.storage.campaigns import CampaignStore
from app.trackers.binance_wallet_parser import BinanceWalletCampaignParser


class FakeTgeLifecycle:
    def __init__(self):
        self.items = []

    async def ingest(self, campaign_id, tge, status, notify=True):
        self.items.append((campaign_id, tge, status, notify))
        return True


class FakeMarket:
    async def spot(self, symbol):
        assert symbol == "BNB"
        return SimpleNamespace(price=600.0)


@pytest.mark.asyncio
async def test_pre_access_tge_is_stored_separately_and_correlated(tmp_path) -> None:
    database = Database(str(tmp_path / "wallet-tge.sqlite3"))
    await database.initialize()
    lifecycle = FakeTgeLifecycle()
    parser = BinanceWalletCampaignParser(
        database, tge_lifecycle=lifecycle, market_service=FakeMarket()
    )
    start = datetime.now(timezone.utc) + timedelta(hours=1)
    end = start + timedelta(hours=2)
    payload = {
        "campaign": {
            "campaignId": "wallet-tge-1",
            "campaignName": "Example Token Sale",
            "campaignType": "PRE_ACCESS",
            "campaignSource": "Binance Wallet",
            "type": "FSFC",
            "tokenSymbol": "EXM",
            "tokenAddress": "0x" + "a" * 40,
            "totalAllocation": "1000000 EXM",
            "tokenPrice": "0.01 BNB",
            "targetRaise": "100 BNB",
            "userCap": "5 BNB",
            "alphaPoints": "200",
            "cost": "1 BNB",
            "totalSlots": "1000",
            "totalParticipants": "50",
            "totalRaised": "0 BNB",
            "startTime": start.isoformat(),
            "endTime": end.isoformat(),
            "status": "upcoming",
        }
    }
    count = await parser.process_response(
        "https://api.pancakeswap.finance/campaigns",
        "https://pi.pancakeswap.finance/?campaignId=wallet-tge-1",
        payload,
        notify=False,
    )
    assert count == 1
    wallet_record = await CampaignStore(database).get("binance_wallet", "wallet-tge-1")
    assert wallet_record["payload"]["campaign_type"] == "PRE-ACCESS"
    assert len(lifecycle.items) == 1
    campaign_id, tge, status, notify = lifecycle.items[0]
    assert campaign_id == "wallet-tge-1"
    assert tge.token == "EXM"
    assert tge.bnb_usd == 600
    assert tge.campaign_type == "FSFC"
    assert status == "upcoming"
    assert notify is False
