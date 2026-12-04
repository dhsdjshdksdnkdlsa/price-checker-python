from datetime import UTC, datetime, timedelta

import pytest

from app.storage.database import Database
from app.trackers.binance_wallet_parser import BinanceWalletCampaignParser


@pytest.mark.asyncio
async def test_parser_saves_only_complete_pre_access_campaigns(tmp_path) -> None:
    database = Database(str(tmp_path / "wallet.sqlite3"))
    await database.initialize()
    parser = BinanceWalletCampaignParser(database)
    start = datetime.now(UTC) - timedelta(minutes=1)
    end = datetime.now(UTC) + timedelta(hours=2)
    payload = {
        "data": {
            "campaigns": [
                {
                    "campaignId": "paccess-001",
                    "campaignName": "Example Pre-Access",
                    "campaignType": "PRE_ACCESS",
                    "campaignSource": "Binance Wallet",
                    "type": "FSFC",
                    "tokenSymbol": "EXM",
                    "tokenAddress": "0x" + "a" * 40,
                    "totalAllocation": "1000000",
                    "tokenPrice": "0.25",
                    "targetRaise": "100",
                    "userCap": "5",
                    "alphaPoints": "200",
                    "cost": "1 USDT",
                    "totalSlots": "10000",
                    "startTime": start.isoformat(),
                    "endTime": end.isoformat(),
                    "status": "active",
                }
            ]
        }
    }
    count = await parser.process_response(
        "https://api.pancakeswap.finance/campaigns",
        "https://pi.pancakeswap.finance/?campaignId=campaign-001",
        payload,
    )
    assert count == 1
    rows = await database.get_active_campaigns("binance_wallet")
    assert rows[0]["token"] == "EXM"
    assert rows[0]["campaign_type"] == "PRE-ACCESS"


@pytest.mark.asyncio
async def test_parser_rejects_unassociated_page_and_incomplete_data(tmp_path) -> None:
    database = Database(str(tmp_path / "wallet.sqlite3"))
    await database.initialize()
    parser = BinanceWalletCampaignParser(database)
    ordinary = {"id": "random", "symbol": "ABC", "type": "IDO"}
    assert (
        await parser.process_response(
            "https://api.pancakeswap.finance/data",
            "https://pancakeswap.finance/swap",
            ordinary,
        )
        == 0
    )

    unrelated_preaccess = {"id": "unrelated", "campaignType": "PRE_ACCESS"}
    assert (
        await parser.process_response(
            "https://api.pancakeswap.finance/data",
            "https://pi.pancakeswap.finance/pre-access",
            unrelated_preaccess,
        )
        == 0
    )

    incomplete = {
        "id": "missing-fields",
        "campaignType": "PRE_ACCESS",
        "campaignSource": "Binance Wallet",
    }
    assert (
        await parser.process_response(
            "https://api.pancakeswap.finance/data",
            "https://pi.pancakeswap.finance/pre-access",
            incomplete,
        )
        == 1
    )
    assert await database.get_active_campaigns("binance_wallet") == []
