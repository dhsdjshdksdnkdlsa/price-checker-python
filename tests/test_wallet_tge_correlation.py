from datetime import UTC, datetime, timedelta

import pytest

from app.storage.campaigns import CampaignStore
from app.storage.database import Database
from app.trackers.binance_wallet_parser import BinanceWalletCampaignParser


@pytest.mark.asyncio
async def test_binance_wallet_pre_access_is_stored_separately_from_alpha_tge(tmp_path) -> None:
    database = Database(str(tmp_path / "wallet-tge.sqlite3"))
    await database.initialize()
    parser = BinanceWalletCampaignParser(database)
    start = datetime.now(UTC) + timedelta(hours=1)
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
            "status": "active",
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
    assert wallet_record["status"] == "upcoming"
    assert await database.get_active_campaigns("alpha_tge") == []
