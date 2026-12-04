from pathlib import Path
import aiosqlite


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS price_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    target_price REAL NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('above', 'below')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    triggered_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_price_alerts_active
ON price_alerts(is_active, symbol);

CREATE TABLE IF NOT EXISTS notification_dedup (
    dedup_key TEXT PRIMARY KEY,
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_sent_at TEXT
);

CREATE TABLE IF NOT EXISTS scanner_state (
    scanner_name TEXT PRIMARY KEY,
    cursor TEXT,
    baseline_complete INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS announcement_subscribers (
    chat_id INTEGER PRIMARY KEY,
    chat_type TEXT NOT NULL,
    title TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Database:
    def __init__(self, path: str) -> None:
        self.path = Path(path)

    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA)
            await db.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1)")
            await db.commit()

    async def connect(self) -> aiosqlite.Connection:
        db = await aiosqlite.connect(self.path)
        db.row_factory = aiosqlite.Row
        return db

    async def register_subscriber(self, chat_id: int, chat_type: str,
                                  title: str | None) -> None:
        async with await self.connect() as db:
            await db.execute(
                """INSERT INTO announcement_subscribers(chat_id,chat_type,title,is_active)
                   VALUES(?,?,?,1)
                   ON CONFLICT(chat_id) DO UPDATE SET chat_type=excluded.chat_type,
                   title=excluded.title,is_active=1,updated_at=CURRENT_TIMESTAMP""",
                (chat_id, chat_type, title),
            )
            await db.commit()

    async def deactivate_subscriber(self, chat_id: int) -> None:
        async with await self.connect() as db:
            await db.execute(
                """UPDATE announcement_subscribers SET is_active=0,
                   updated_at=CURRENT_TIMESTAMP WHERE chat_id=?""", (chat_id,)
            )
            await db.commit()

    async def get_subscribers(self) -> list[int]:
        async with await self.connect() as db:
            cursor = await db.execute(
                "SELECT chat_id FROM announcement_subscribers WHERE is_active=1"
            )
            return [int(row["chat_id"]) for row in await cursor.fetchall()]
