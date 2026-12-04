import pytest
from app.storage.database import Database


@pytest.mark.asyncio
async def test_campaign_registry_returns_only_verified_active(tmp_path) -> None:
    database = Database(str(tmp_path / "campaigns.sqlite3"))
    await database.initialize()
    await database.save_campaign(
        "alpha_tge", "live-1", "active", True, {"token": "LIVE"}
    )
    await database.save_campaign(
        "alpha_tge", "ended-1", "ended", True, {"token": "ENDED"}
    )
    await database.save_campaign(
        "alpha_tge", "unverified-1", "active", False, {"token": "UNVERIFIED"}
    )
    rows = await database.get_active_campaigns("alpha_tge")
    assert rows == [{"token": "LIVE"}]
