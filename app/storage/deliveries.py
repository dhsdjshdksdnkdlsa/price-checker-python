class DeliveryStore:
    def __init__(self, database) -> None:
        self.database = database

    async def initialize(self) -> None:
        async with await self.database.connect() as db:
            await db.execute(
                """CREATE TABLE IF NOT EXISTS campaign_deliveries (
                    tracker TEXT NOT NULL,
                    campaign_id TEXT NOT NULL,
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER,
                    message_type TEXT NOT NULL,
                    last_percent REAL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(tracker,campaign_id,chat_id,message_type)
                )"""
            )
            await db.commit()

    async def get(
        self, tracker: str, campaign_id: str, chat_id: int, message_type: str
    ) -> dict | None:
        async with await self.database.connect() as db:
            cursor = await db.execute(
                """SELECT * FROM campaign_deliveries
                   WHERE tracker=? AND campaign_id=? AND chat_id=? AND message_type=?""",
                (tracker, campaign_id, chat_id, message_type),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def save(
        self,
        tracker: str,
        campaign_id: str,
        chat_id: int,
        message_id: int,
        message_type: str,
        last_percent: float | None = None,
        completed: bool = False,
    ) -> None:
        async with await self.database.connect() as db:
            await db.execute(
                """INSERT INTO campaign_deliveries
                   (tracker,campaign_id,chat_id,message_id,message_type,last_percent,completed)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(tracker,campaign_id,chat_id,message_type) DO UPDATE SET
                   message_id=excluded.message_id,last_percent=excluded.last_percent,
                   completed=excluded.completed,updated_at=CURRENT_TIMESTAMP""",
                (
                    tracker,
                    campaign_id,
                    chat_id,
                    message_id,
                    message_type,
                    last_percent,
                    int(completed),
                ),
            )
            await db.commit()

    async def update_progress(
        self,
        tracker: str,
        campaign_id: str,
        chat_id: int,
        message_type: str,
        percent: float,
        completed: bool = False,
    ) -> None:
        async with await self.database.connect() as db:
            await db.execute(
                """UPDATE campaign_deliveries SET last_percent=?,completed=?,
                   updated_at=CURRENT_TIMESTAMP
                   WHERE tracker=? AND campaign_id=? AND chat_id=? AND message_type=?""",
                (percent, int(completed), tracker, campaign_id, chat_id, message_type),
            )
            await db.commit()
