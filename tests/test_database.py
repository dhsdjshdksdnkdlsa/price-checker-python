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
