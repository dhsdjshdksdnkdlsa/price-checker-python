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
        contract="0x" + "a" * 40,
        claimed_percent=0,
        end_utc=(start + timedelta(hours=1)).isoformat(),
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
    invalid_contract = complete_item(start)
    invalid_contract.contract = "0xabc"
    assert not await lifecycle.ingest("campaign-invalid-contract", invalid_contract)
    assert bot.sent == []

    item = complete_item(start)
    assert await lifecycle.ingest("campaign-1", item, status="upcoming")
    assert len(bot.sent) == 2
    assert "NEW airdrop detect" in bot.sent[0]["text"]
    assert "ALPHA TOKEN DETECTED" in bot.sent[1]["text"]
    assert bot.sent[1]["reply_markup"] is not None

    await lifecycle.check_reminders(now=start - timedelta(minutes=5))
    assert len(bot.sent) == 3
    assert "BINANCE ALPHA AIRDROP REMINDER" in bot.sent[2]["text"]

    await lifecycle.update_claimed_percent("campaign-1", 25)
    assert len(bot.edited) == 1
    assert "Claimed: 25%" in bot.edited[0]["text"]

    await lifecycle.update_claimed_percent("campaign-1", 100)
    assert len(bot.edited) == 2
    assert "ALPHA AIRDROP COMPLETED" in bot.edited[1]["text"]
    assert "Network: BNB Chain" in bot.edited[1]["text"]
    assert ("Contract: 0x" + "a" * 40) in bot.edited[1]["text"]
    assert "End Time:" in bot.edited[1]["text"]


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


@pytest.mark.asyncio
async def test_postponed_airdrop_sends_unknown_then_verified_start_update(tmp_path) -> None:
    database = Database(str(tmp_path / "postponed.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-1003, "supergroup", "Test group")
    bot = FakeBot()
    lifecycle = AlphaAirdropLifecycle(database, bot)
    await lifecycle.initialize()

    postponed = AlphaAirdrop(
        token="SAMPLE",
        network="BNB Chain",
        contract="0x" + "a" * 40,
        postponed=True,
    )
    assert await lifecycle.ingest("campaign-postponed", postponed, status="postponed")
    assert len(bot.sent) == 1
    assert bot.sent[0]["text"].startswith("⏸️ ALPHA AIRDROP POSTPONED")
    assert "🆕 New Start: TBA" in bot.sent[0]["text"]
    assert "📋 Status: Postponed" in bot.sent[0]["text"]
    assert ("📄 Contract: 0x" + "a" * 40) in bot.sent[0]["text"]

    verified = complete_item(datetime.now(UTC) + timedelta(hours=2))
    assert await lifecycle.ingest("campaign-postponed", verified, status="upcoming")
    assert len(bot.sent) == 2
    assert await lifecycle.ingest("campaign-postponed", verified, status="upcoming")
    assert len(bot.sent) == 2
    assert bot.sent[1]["text"].startswith("⏸️ ALPHA AIRDROP POSTPONED")
    assert "🆕 New Start:" in bot.sent[1]["text"]
    assert "📋 Status: Postponed" in bot.sent[1]["text"]
    assert "🌐 Network: BNB Chain" in bot.sent[1]["text"]
    assert ("📄 Contract: 0x" + "a" * 40) in bot.sent[1]["text"]

    assert await lifecycle.ingest("campaign-postponed", verified, status="upcoming")
    assert len(bot.sent) == 2


@pytest.mark.asyncio
async def test_early_alpha_token_contract_signal_is_deduplicated(tmp_path) -> None:
    database = Database(str(tmp_path / "alpha-token-signal.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-1004, "supergroup", "Alpha group")
    bot = FakeBot()
    lifecycle = AlphaAirdropLifecycle(database, bot)
    await lifecycle.initialize()

    contract = "0x" + "b" * 40
    assert await lifecycle.notify_token_contract(contract, "EARLY", "BSC")
    assert len(bot.sent) == 1
    assert bot.sent[0]["text"].startswith("🔍 ALPHA TOKEN DETECTED")
    assert "Token: EARLY" in bot.sent[0]["text"]
    assert "Network: BSC" in bot.sent[0]["text"]
    assert contract in bot.sent[0]["text"]
    assert bot.sent[0]["reply_markup"] is not None

    assert await lifecycle.notify_token_contract(contract, "EARLY", "BSC")
    assert len(bot.sent) == 1


@pytest.mark.asyncio
async def test_airdrop_time_tracker_activates_at_scheduled_start(tmp_path) -> None:
    database = Database(str(tmp_path / "airdrop-time.sqlite3"))
    await database.initialize()
    await database.register_subscriber(-1005, "supergroup", "Alpha time group")
    bot = FakeBot()
    lifecycle = AlphaAirdropLifecycle(database, bot)
    await lifecycle.initialize()
    start = datetime.now(UTC) + timedelta(hours=1)
    await lifecycle.ingest(
        "campaign-time", complete_item(start), status="upcoming", notify=False
    )

    await lifecycle.refresh_time_status(now=start + timedelta(minutes=1))

    record = await database.get_active_campaigns("alpha_airdrop")
    assert len(record) == 1
    assert record[0]["token"] == "SAMPLE"
    assert any("NEW airdrop detect" in item["text"] for item in bot.sent)
