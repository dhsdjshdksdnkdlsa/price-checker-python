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


@pytest.mark.asyncio
async def test_alert_list_and_delete_are_scoped_to_chat(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    service = AlertService(database)
    first = await service.create(123, 456, "BTC", 100000, "above")
    await service.create(123, 456, "ETH", 4000, "above")
    await service.create(999, 888, "BTC", 90000, "below")

    visible = await service.active(chat_id=123)
    assert [row["id"] for row in visible] == [first, first + 1]
    assert await service.delete_symbol(123, "BTC") == 1
    assert [row["symbol"] for row in await service.active(chat_id=123)] == ["ETH"]
    assert len(await service.active(chat_id=999)) == 1


@pytest.mark.asyncio
async def test_delete_all_removes_every_active_alert_in_chat_only(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    service = AlertService(database)
    await service.create(123, 456, "BTC", 100000, "above")
    await service.create(123, 456, "ETH", 4000, "above")
    await service.create(999, 888, "SOL", 200, "below")

    assert await service.delete_all(123) == 2
    assert await service.active(chat_id=123) == []
    assert len(await service.active(chat_id=999)) == 1
