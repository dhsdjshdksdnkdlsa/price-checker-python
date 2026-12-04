import pytest

from app.alerts.service import AlertService
from app.storage.database import Database


@pytest.mark.asyncio
async def test_price_alert_is_persisted_and_triggered_once(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    service = AlertService(database)
    alert_id = await service.create(123, 456, "BTC", 100000, "above")
    alerts = await service.active()
    assert len(alerts) == 1
    assert alerts[0]["id"] == alert_id
    assert alerts[0]["symbol"] == "BTC"
    await service.mark_triggered(alert_id)
    assert await service.active() == []


@pytest.mark.asyncio
async def test_price_alert_rejects_invalid_direction(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    service = AlertService(database)
    with pytest.raises(ValueError):
        await service.create(123, 456, "BTC", 100000, "sideways")
