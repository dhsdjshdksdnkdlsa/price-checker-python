import json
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
CREATE INDEX IF NOT EXISTS idx_price_alerts_active ON price_alerts(is_active, symbol);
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
CREATE TABLE IF NOT EXISTS chain_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    watched_address TEXT NOT NULL,
    tx_hash TEXT NOT NULL,
    event_type TEXT NOT NULL,
    block_number INTEGER NOT NULL,
    payload TEXT NOT NULL,
    observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(watched_address, tx_hash, event_type)
);
CREATE INDEX IF NOT EXISTS idx_chain_events_address_block
ON chain_events(watched_address, block_number);
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracker TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    status TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    payload TEXT NOT NULL,
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(tracker, campaign_id)
);
CREATE INDEX IF NOT EXISTS idx_campaigns_active
ON campaigns(tracker, status, verified);
CREATE TABLE IF NOT EXISTS source_responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    request_url TEXT NOT NULL,
    payload_hash TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL,
    captured_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_source_responses_source
ON source_responses(source, captured_at);
CREATE TABLE IF NOT EXISTS announcement_archive (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange TEXT NOT NULL,
    article_key TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    published_at TEXT NOT NULL,
    campaign INTEGER NOT NULL DEFAULT 0,
    archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(exchange, article_key)
);
CREATE INDEX IF NOT EXISTS idx_announcement_archive_lookup
ON announcement_archive(exchange, published_at DESC);
CREATE TABLE IF NOT EXISTS market_listings (
    exchange TEXT NOT NULL,
    market_type TEXT NOT NULL DEFAULT 'spot',
    symbol TEXT NOT NULL,
    base_asset TEXT NOT NULL,
    quote_asset TEXT NOT NULL,
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(exchange, market_type, symbol)
);
CREATE INDEX IF NOT EXISTS idx_market_listings_pair
ON market_listings(base_asset, quote_asset, market_type);
"""


class _ConnectionContext:
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self.connection = connection

    async def __aenter__(self) -> aiosqlite.Connection:
        return self.connection

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        await self.connection.close()


class Database:
    SQLITE_TIMEOUT_SECONDS = 30
    SQLITE_BUSY_TIMEOUT_MS = 30_000

    def __init__(self, path: str) -> None:
        self.path = Path(path)

    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path, timeout=self.SQLITE_TIMEOUT_SECONDS) as db:
            # WAL allows readers to continue while background scanners write.
            # busy_timeout makes concurrent writers wait instead of failing immediately.
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA synchronous=NORMAL")
            await db.execute(f"PRAGMA busy_timeout={self.SQLITE_BUSY_TIMEOUT_MS}")
            await db.executescript(SCHEMA)
            await db.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1)")
            await db.commit()

    async def connect(self) -> _ConnectionContext:
        connection = await aiosqlite.connect(self.path, timeout=self.SQLITE_TIMEOUT_SECONDS)
        await connection.execute(f"PRAGMA busy_timeout={self.SQLITE_BUSY_TIMEOUT_MS}")
        connection.row_factory = aiosqlite.Row
        return _ConnectionContext(connection)

    async def register_subscriber(self, chat_id: int, chat_type: str, title: str | None) -> None:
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
                   updated_at=CURRENT_TIMESTAMP WHERE chat_id=?""",
                (chat_id,),
            )
            await db.commit()

    async def get_subscribers(self) -> list[int]:
        async with await self.connect() as db:
            cursor = await db.execute(
                "SELECT chat_id FROM announcement_subscribers WHERE is_active=1"
            )
            return [int(row["chat_id"]) for row in await cursor.fetchall()]

    async def get_scanner_cursor(self, name: str) -> tuple[int | None, bool]:
        async with await self.connect() as db:
            cursor = await db.execute(
                "SELECT cursor,baseline_complete FROM scanner_state WHERE scanner_name=?",
                (name,),
            )
            row = await cursor.fetchone()
            if row is None:
                return None, False
            return (int(row["cursor"]) if row["cursor"] else None, bool(row["baseline_complete"]))

    async def set_scanner_cursor(
        self, name: str, cursor_value: int, baseline_complete: bool = True
    ) -> None:
        async with await self.connect() as db:
            await db.execute(
                """INSERT INTO scanner_state(scanner_name,cursor,baseline_complete)
                   VALUES(?,?,?)
                   ON CONFLICT(scanner_name) DO UPDATE SET cursor=excluded.cursor,
                   baseline_complete=excluded.baseline_complete,updated_at=CURRENT_TIMESTAMP""",
                (name, str(cursor_value), int(baseline_complete)),
            )
            await db.commit()

    async def save_campaign(
        self, tracker: str, campaign_id: str, status: str, verified: bool, payload: dict
    ) -> None:
        async with await self.connect() as db:
            await db.execute(
                """INSERT INTO campaigns(tracker,campaign_id,status,verified,payload)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(tracker,campaign_id) DO UPDATE SET
                   status=excluded.status,verified=excluded.verified,
                   payload=excluded.payload,updated_at=CURRENT_TIMESTAMP""",
                (
                    tracker,
                    campaign_id,
                    status,
                    int(verified),
                    json.dumps(payload, separators=(",", ":"), default=str),
                ),
            )
            await db.commit()

    async def save_source_response(
        self, source: str, request_url: str, payload_hash: str, payload: dict
    ) -> bool:
        async with await self.connect() as db:
            cursor = await db.execute(
                """INSERT OR IGNORE INTO source_responses
                   (source,request_url,payload_hash,payload) VALUES(?,?,?,?)""",
                (
                    source,
                    request_url,
                    payload_hash,
                    json.dumps(payload, separators=(",", ":"), default=str),
                ),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def save_announcement(
        self,
        exchange: str,
        article_key: str,
        title: str,
        url: str,
        published_at: str,
        campaign: bool = False,
    ) -> None:
        async with await self.connect() as db:
            await db.execute(
                """INSERT INTO announcement_archive
                   (exchange,article_key,title,url,published_at,campaign)
                   VALUES(?,?,?,?,?,?)
                   ON CONFLICT(exchange,article_key) DO UPDATE SET
                   title=excluded.title,url=excluded.url,
                   published_at=excluded.published_at,campaign=excluded.campaign""",
                (exchange.lower(), article_key, title, url, published_at, int(campaign)),
            )
            await db.execute(
                "DELETE FROM announcement_archive WHERE archived_at < datetime('now','-363 days')"
            )
            await db.commit()

    async def search_announcements(
        self,
        exchange: str,
        *,
        published_date: str | None = None,
        topic: str | None = None,
        limit: int = 10,
    ) -> list[dict]:
        query = "SELECT title,url,published_at,campaign FROM announcement_archive WHERE exchange=?"
        params: list = [exchange.lower()]
        if published_date:
            query += " AND substr(published_at,1,10)=?"
            params.append(published_date)
        if topic:
            query += " AND lower(title) LIKE ?"
            params.append(f"%{topic.lower()}%")
        query += " ORDER BY published_at DESC,id DESC LIMIT ?"
        params.append(limit if not topic else 1)
        async with await self.connect() as db:
            await db.execute(
                "DELETE FROM announcement_archive WHERE archived_at < datetime('now','-363 days')"
            )
            cursor = await db.execute(query, params)
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_active_campaigns(self, tracker: str) -> list[dict]:
        async with await self.connect() as db:
            cursor = await db.execute(
                """SELECT payload FROM campaigns
                   WHERE tracker=? AND status='active' AND verified=1
                   ORDER BY first_seen_at""",
                (tracker,),
            )
            rows = await cursor.fetchall()
            return [json.loads(row["payload"]) for row in rows]

    async def save_market_listings(
        self, exchange: str, market_type: str, listings: list[dict]
    ) -> int:
        """Upsert a complete exchange snapshot without sending user notifications."""
        values = [
            (
                exchange.lower(),
                market_type,
                str(item["symbol"]).upper(),
                str(item["base"]).upper(),
                str(item["quote"]).upper(),
            )
            for item in listings
            if isinstance(item, dict)
            and item.get("symbol")
            and item.get("base")
            and item.get("quote")
        ]
        if not values:
            return 0
        async with await self.connect() as db:
            before = db.total_changes
            await db.executemany(
                """INSERT INTO market_listings
                   (exchange,market_type,symbol,base_asset,quote_asset)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(exchange,market_type,symbol) DO UPDATE SET
                   base_asset=excluded.base_asset,quote_asset=excluded.quote_asset,
                   last_seen_at=CURRENT_TIMESTAMP""",
                values,
            )
            await db.commit()
            return db.total_changes - before

    async def find_market_listings(
        self, base: str, quote: str, market_type: str = "spot"
    ) -> list[dict]:
        async with await self.connect() as db:
            cursor = await db.execute(
                """SELECT exchange,symbol,base_asset,quote_asset,first_seen_at,last_seen_at
                   FROM market_listings
                   WHERE base_asset=? AND quote_asset=? AND market_type=?
                   ORDER BY CASE exchange
                     WHEN 'binance' THEN 1 WHEN 'okx' THEN 2 WHEN 'bitget' THEN 3
                     WHEN 'bybit' THEN 4 WHEN 'mexc' THEN 5 WHEN 'gateio' THEN 6
                     WHEN 'kucoin' THEN 7 WHEN 'kraken' THEN 8 WHEN 'bingx' THEN 9
                     WHEN 'coinbase' THEN 10 WHEN 'htx' THEN 11 WHEN 'upbit' THEN 12
                     WHEN 'weex' THEN 13 WHEN 'binance_alpha' THEN 14 ELSE 99 END""",
                (base.upper(), quote.upper(), market_type),
            )
            return [dict(row) for row in await cursor.fetchall()]

    async def resolve_market_pair(self, raw_pair: str) -> tuple[str, str] | None:
        """Resolve a concatenated pair against the live exchange catalogue."""
        value = raw_pair.strip().upper().replace("/", "").replace("-", "").replace("_", "")
        async with await self.connect() as db:
            cursor = await db.execute(
                """SELECT base_asset,quote_asset FROM market_listings
                   WHERE market_type='spot' AND base_asset || quote_asset=?
                   ORDER BY CASE exchange
                     WHEN 'binance' THEN 1 WHEN 'okx' THEN 2 WHEN 'bitget' THEN 3
                     WHEN 'bybit' THEN 4 WHEN 'mexc' THEN 5 WHEN 'gateio' THEN 6
                     WHEN 'kucoin' THEN 7 WHEN 'kraken' THEN 8 WHEN 'bingx' THEN 9
                     WHEN 'coinbase' THEN 10 WHEN 'htx' THEN 11 WHEN 'upbit' THEN 12
                     WHEN 'weex' THEN 13 ELSE 99 END LIMIT 1""",
                (value,),
            )
            row = await cursor.fetchone()
            return (str(row["base_asset"]), str(row["quote_asset"])) if row else None
