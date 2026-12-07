from pathlib import Path

import pytest

from app.storage.database import Database


@pytest.mark.asyncio
async def test_database_initializes(tmp_path: Path) -> None:
    database = Database(str(tmp_path / "test.sqlite3"))
    await database.initialize()

    async with await database.connect() as db:
        cursor = await db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='price_alerts'"
        )
        row = await cursor.fetchone()
        assert row is not None


@pytest.mark.asyncio
async def test_announcement_archive_searches_by_date_and_topic(tmp_path: Path) -> None:
    database = Database(str(tmp_path / "announcements.sqlite3"))
    await database.initialize()
    await database.save_announcement(
        "binance",
        "article-1",
        "Introducing Gacha on Binance Wallet",
        "https://www.binance.com/en/support/announcement/article-1",
        "2026-11-25 10:50",
        False,
    )
    await database.save_announcement(
        "binance",
        "article-2",
        "Introducing Gacha on Binance Wallet - Details",
        "https://www.binance.com/en/support/announcement/article-2",
        "2026-11-25 11:00",
        False,
    )
    await database.save_announcement(
        "okx",
        "okx-1",
        "OKX Trading Rewards Campaign",
        "https://www.okx.com/help/okx-1",
        "2026-11-25 12:00",
        True,
    )

    dated = await database.search_announcements("binance", published_date="2026-11-25")
    assert len(dated) == 2
    topic = await database.search_announcements("binance", topic="Gacha")
    assert len(topic) == 1
    assert topic[0]["title"] == "Introducing Gacha on Binance Wallet - Details"
    other_exchange = await database.search_announcements("okx", topic="rewards")
    assert len(other_exchange) == 1


@pytest.mark.asyncio
async def test_announcement_archive_expires_after_363_days(tmp_path: Path) -> None:
    database = Database(str(tmp_path / "expiry.sqlite3"))
    await database.initialize()
    await database.save_announcement(
        "binance",
        "old-article",
        "Old announcement",
        "https://www.binance.com/old",
        "2025-01-01 10:00",
    )
    async with await database.connect() as db:
        await db.execute(
            "UPDATE announcement_archive SET archived_at=datetime('now','-364 days')"
        )
        await db.commit()

    rows = await database.search_announcements("binance")
    assert rows == []


@pytest.mark.asyncio
async def test_database_uses_wal_and_busy_timeout(tmp_path: Path) -> None:
    database = Database(str(tmp_path / "wal.sqlite3"))
    await database.initialize()

    async with await database.connect() as db:
        journal = await (await db.execute("PRAGMA journal_mode")).fetchone()
        timeout = await (await db.execute("PRAGMA busy_timeout")).fetchone()

    assert str(journal[0]).lower() == "wal"
    assert int(timeout[0]) >= 30_000


@pytest.mark.asyncio
async def test_concurrent_database_writes_wait_instead_of_locking(tmp_path: Path) -> None:
    import asyncio

    database = Database(str(tmp_path / "concurrent.sqlite3"))
    await database.initialize()

    async def save(index: int) -> None:
        await database.save_announcement(
            "test",
            f"article-{index}",
            f"Announcement {index}",
            f"https://example.com/{index}",
            "2026-12-07 10:00",
        )

    await asyncio.gather(*(save(index) for index in range(40)))
    rows = await database.search_announcements("test", limit=50)
    assert len(rows) == 40
