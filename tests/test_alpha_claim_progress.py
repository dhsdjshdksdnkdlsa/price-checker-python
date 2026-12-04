import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.storage.database import Database
from app.storage.deliveries import DeliveryStore
from app.trackers.alpha_airdrop import AlphaAirdrop
from app.trackers.alpha_airdrop_lifecycle import (
    ALPHA_AIRDROP_ADDRESS,
    AlphaAirdropLifecycle,
)


class FakeBot:
    def __init__(self):
        self.sent = []
        self.edited = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(message_id=len(self.sent))

    async def edit_message_text(self, **kwargs):
        self.edited.append(kwargs)


@pytest.mark.asyncio
async def test_claim_progress_is_aggregated_and_reminder_is_edited(tmp_path) -> None:
    database = Database(str(tmp_path / "claim-progress.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-3001, "supergroup", "Claim group")
    bot = FakeBot()
    lifecycle = AlphaAirdropLifecycle(database, bot)
    await lifecycle.initialize()
    start = datetime.now(UTC) - timedelta(minutes=1)
    item = AlphaAirdrop(
        token="SAMPLE",
        network="BNB Chain",
        required_points="200",
        cost="10 USDT",
        campaign_type="FSFC",
        total_slots="2",
        start_utc=start.isoformat(),
        contract="0x" + "a" * 40,
        claimed_percent=0,
    )
    await lifecycle.ingest("claim-1", item, status="active")
    await DeliveryStore(database).save(
        "alpha_airdrop", "claim-1", -3001, 55, "reminder", last_percent=0
    )

    async with await database.connect() as db:
        for index, recipient in enumerate(("0x" + "1" * 40, "0x" + "2" * 40)):
            row = {
                "contractAddress": item.contract,
                "from": ALPHA_AIRDROP_ADDRESS,
                "to": recipient,
                "timeStamp": str(int(start.timestamp()) + 10 + index),
                "hash": f"0x{index:064x}",
                "blockNumber": str(100 + index),
                "logIndex": str(index),
            }
            await db.execute(
                """INSERT INTO chain_events
                   (watched_address,tx_hash,event_type,block_number,payload)
                   VALUES(?,?,?,?,?)""",
                (
                    ALPHA_AIRDROP_ADDRESS,
                    row["hash"],
                    f"token_transfer:{index}",
                    100 + index,
                    json.dumps(row),
                ),
            )
        await db.commit()

    await lifecycle.refresh_claim_progress()
    assert "Claimed: 100%" in bot.edited[-1]["text"]
    assert "ALPHA AIRDROP COMPLETED" in bot.edited[-1]["text"]
    assert await database.get_active_campaigns("alpha_airdrop") == []
    assert len(bot.sent) == 2
    assert "ALPHA TOKEN DETECTED" in bot.sent[1]["text"]
    copy_button = bot.sent[1]["reply_markup"].inline_keyboard[0][0]
    assert copy_button.copy_text.text == item.contract
