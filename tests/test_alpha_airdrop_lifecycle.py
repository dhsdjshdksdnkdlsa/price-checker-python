from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.storage.database import Database
from app.trackers.alpha_airdrop import AlphaAirdrop
from app.trackers.alpha_airdrop_lifecycle import AlphaAirdropLifecycle


class FakeBot:
    def __init__(self) -> None:
        self.sent = []
        self.edited = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(message_id=len(self.sent))

    async def edit_message_text(self, **kwargs):
        self.edited.append(kwargs)


def complete_item(start: datetime, points: int = 200) -> AlphaAirdrop:
    return AlphaAirdrop(
        token="SAMPLE",
        network="BNB Chain",
        required_points=str(points),
        cost="10 USDT",
        campaign_type="FSFC",
        total_slots="1000",
        start_utc=start.isoformat(),
        contract="0xabc",
        claimed_percent=0,
    )


@pytest.mark.asyncio
async def test_airdrop_lifecycle_requires_verified_fields_and_edits_reminder(tmp_path) -> None:
    database = Database(str(tmp_path / "airdrop.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-1001, "supergroup", "Test group")
    bot = FakeBot()
    lifecycle = AlphaAirdropLifecycle(database, bot)
    await lifecycle.initialize()
    start = datetime.now(UTC) + timedelta(minutes=5)

    incomplete = AlphaAirdrop(token="SAMPLE", network="BNB Chain")
    assert not await lifecycle.ingest("campaign-1", incomplete)
    assert bot.sent == []

    item = complete_item(start)
    assert await lifecycle.ingest("campaign-1", item, status="upcoming")
    assert len(bot.sent) == 1
    assert "NEW airdrop detect" in bot.sent[0]["text"]

    await lifecycle.check_reminders(now=start - timedelta(minutes=5))
    assert len(bot.sent) == 2
    assert "AIRDROP REMINDER" in bot.sent[1]["text"]

    await lifecycle.update_claimed_percent("campaign-1", 25)
    assert len(bot.edited) == 1
    assert "Claimed: 25%" in bot.edited[0]["text"]

    await lifecycle.update_claimed_percent("campaign-1", 100)
    assert len(bot.edited) == 2
    assert "ALPHA AIRDROP COMPLETED" in bot.edited[1]["text"]


@pytest.mark.asyncio
async def test_points_reduction_sends_separate_notice(tmp_path) -> None:
    database = Database(str(tmp_path / "points.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-1002, "supergroup", "Test group")
    bot = FakeBot()
    lifecycle = AlphaAirdropLifecycle(database, bot)
    await lifecycle.initialize()
    start = datetime.now(UTC) + timedelta(hours=1)

    await lifecycle.ingest("campaign-2", complete_item(start, 200))
    await lifecycle.ingest("campaign-2", complete_item(start, 150))
    assert any("AIRDROP points decreased" in item["text"] for item in bot.sent)
