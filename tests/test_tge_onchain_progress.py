import json
from decimal import Decimal

import pytest

from app.storage.campaigns import CampaignStore
from app.storage.database import Database
from app.trackers.alpha_tge import TGE
from app.trackers.alpha_tge_lifecycle import AlphaTgeLifecycle

TGE_ADDRESS = "0x46c84f9493acb866a8465b0eb16ae2da1e404922"


class FakeBot:
    async def send_message(self, **kwargs):
        raise AssertionError("notify=False must not send TGE notifications")


@pytest.mark.asyncio
async def test_tge_onchain_progress_aggregates_only_valid_in_window_deposits(tmp_path) -> None:
    database = Database(str(tmp_path / "tge-onchain.sqlite3"))
    await database.initialize()
    lifecycle = AlphaTgeLifecycle(database, FakeBot())
    await lifecycle.initialize()
    tge = TGE(
        token="EXM",
        contract="0x" + "a" * 40,
        offering=Decimal("1000000"),
        target_bnb=Decimal("100"),
        raised_bnb=Decimal("0"),
        user_cap_bnb=Decimal("5"),
        token_price_bnb=Decimal("0.0001"),
        bnb_usd=Decimal("600"),
        participants=0,
        slots=1000,
        start_utc="2026-12-04T10:00:00+00:00",
        end_utc="2026-12-04T12:00:00+00:00",
        campaign_type="FSFC",
        required_points=200,
        cost=Decimal("1"),
    )
    await lifecycle.ingest("tge-onchain-1", tge, "active", notify=False)

    rows = [
        {
            "hash": "0x" + "1" * 64,
            "blockNumber": "100",
            "to": TGE_ADDRESS,
            "from": "0x" + "1" * 40,
            "value": str(5 * 10**18),
            "timeStamp": "1796378300",
            "isError": "0",
            "txreceipt_status": "1",
        },
        {
            "hash": "0x" + "2" * 64,
            "blockNumber": "101",
            "to": TGE_ADDRESS,
            "from": "0x" + "2" * 40,
            "value": str(10**18),
            "timeStamp": "1796378500",
            "isError": "0",
            "txreceipt_status": "1",
        },
        {
            "hash": "0x" + "3" * 64,
            "blockNumber": "102",
            "to": TGE_ADDRESS,
            "from": "0x" + "3" * 40,
            "value": str(2 * 10**18),
            "timeStamp": "1796378600",
            "isError": "0",
            "txreceipt_status": "1",
        },
        {
            "hash": "0x" + "4" * 64,
            "blockNumber": "103",
            "to": TGE_ADDRESS,
            "from": "0x" + "4" * 40,
            "value": str(9 * 10**18),
            "timeStamp": "1796378700",
            "isError": "1",
            "txreceipt_status": "0",
        },
    ]
    async with await database.connect() as db:
        for row in rows:
            await db.execute(
                """INSERT INTO chain_events
                   (watched_address,tx_hash,event_type,block_number,payload)
                   VALUES(?,?,?,?,?)""",
                (
                    TGE_ADDRESS,
                    row["hash"],
                    "native_tx",
                    int(row["blockNumber"]),
                    json.dumps(row),
                ),
            )
        await db.commit()

    await lifecycle.refresh_onchain_progress()
    record = await CampaignStore(database).get("alpha_tge", "tge-onchain-1")
    assert record["payload"]["raised_bnb"] == "3"
    assert record["payload"]["participants"] == 2
