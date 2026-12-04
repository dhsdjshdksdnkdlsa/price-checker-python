from app.storage.database import Database


class AlertService:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self, chat_id: int, user_id: int, symbol: str, target: float, direction: str
    ) -> int:
        if direction not in {"above", "below"}:
            raise ValueError("direction must be above or below")
        async with await self.database.connect() as db:
            cursor = await db.execute(
                """INSERT INTO price_alerts(chat_id,user_id,symbol,target_price,direction)
                   VALUES(?,?,?,?,?)""",
                (chat_id, user_id, symbol.upper(), target, direction),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def active(self) -> list[dict]:
        async with await self.database.connect() as db:
            cursor = await db.execute("SELECT * FROM price_alerts WHERE is_active=1")
            return [dict(row) for row in await cursor.fetchall()]


    async def active(self, chat_id: int | None = None) -> list[dict]:
        query = "SELECT * FROM price_alerts WHERE is_active=1"
        params: tuple = ()
        if chat_id is not None:
            query += " AND chat_id=?"
            params = (chat_id,)
        query += " ORDER BY id"
        async with await self.database.connect() as db:
            cursor = await db.execute(query, params)
            return [dict(row) for row in await cursor.fetchall()]

    async def delete_all(self, chat_id: int) -> int:
        async with await self.database.connect() as db:
            cursor = await db.execute(
                "UPDATE price_alerts SET is_active=0 WHERE chat_id=? AND is_active=1",
                (chat_id,),
            )
            await db.commit()
            return int(cursor.rowcount)

    async def delete_symbol(self, chat_id: int, symbol: str) -> int:
        async with await self.database.connect() as db:
            cursor = await db.execute(
                """UPDATE price_alerts SET is_active=0
                   WHERE chat_id=? AND upper(symbol)=? AND is_active=1""",
                (chat_id, symbol.upper()),
            )
            await db.commit()
            return int(cursor.rowcount)

    async def mark_triggered(self, alert_id: int) -> None:
        async with await self.database.connect() as db:
            await db.execute(
                "UPDATE price_alerts SET is_active=0, triggered_at=CURRENT_TIMESTAMP WHERE id=?",
                (alert_id,),
            )
            await db.commit()
