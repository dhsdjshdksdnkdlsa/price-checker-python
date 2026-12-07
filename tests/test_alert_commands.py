from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import commands
from app.storage.database import Database


class FakeMessage:
    def __init__(self) -> None:
        self.reply_text = AsyncMock()


@pytest.mark.asyncio
async def test_alerts_command_lists_all_active_alerts_in_chat(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    async with await database.connect() as db:
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(123,1,'BTC',100000,'above')"
        )
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(123,2,'ETH',4000,'below')"
        )
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(999,3,'SOL',200,'above')"
        )
        await db.commit()
    message = FakeMessage()
    context = SimpleNamespace(application=SimpleNamespace(bot_data={"database": database}))
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=123), effective_message=message)

    await commands.alerts_command(update, context)

    output = "\n".join(call.args[0] for call in message.reply_text.await_args_list)
    assert "BTC" in output and "ETH" in output
    assert "SOL" not in output


@pytest.mark.asyncio
async def test_delalert_command_deletes_named_coin_in_chat(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    async with await database.connect() as db:
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(123,1,'BTC',100000,'above')"
        )
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(999,2,'BTC',90000,'below')"
        )
        await db.commit()
    message = FakeMessage()
    context = SimpleNamespace(
        args=["BTC"], application=SimpleNamespace(bot_data={"database": database})
    )
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=123), effective_message=message)

    await commands.delalert_command(update, context)

    assert "Deleted 1" in message.reply_text.await_args.args[0]
    async with await database.connect() as db:
        cursor = await db.execute("SELECT chat_id,is_active FROM price_alerts ORDER BY id")
        rows = await cursor.fetchall()
    assert [(row["chat_id"], row["is_active"]) for row in rows] == [(123, 0), (999, 1)]


@pytest.mark.asyncio
async def test_delalerts_command_deletes_all_in_chat(tmp_path) -> None:
    database = Database(str(tmp_path / "alerts.sqlite3"))
    await database.initialize()
    async with await database.connect() as db:
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(123,1,'BTC',100000,'above')"
        )
        await db.execute(
            "INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction) "
            "VALUES(999,2,'ETH',4000,'below')"
        )
        await db.commit()
    message = FakeMessage()
    context = SimpleNamespace(application=SimpleNamespace(bot_data={"database": database}))
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=123), effective_message=message)

    await commands.delalerts_command(update, context)

    assert "Deleted 1" in message.reply_text.await_args.args[0]
    async with await database.connect() as db:
        cursor = await db.execute("SELECT chat_id,is_active FROM price_alerts ORDER BY id")
        rows = await cursor.fetchall()
    assert [(row["chat_id"], row["is_active"]) for row in rows] == [(123, 0), (999, 1)]
