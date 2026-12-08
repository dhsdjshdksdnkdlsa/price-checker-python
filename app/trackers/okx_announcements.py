import asyncio
import html
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.services.http import HttpClient
from app.trackers.announcements import Announcement, announcement_heading

logger = logging.getLogger(__name__)
PKT = ZoneInfo("Asia/Karachi")
API_URL = "https://www.okx.com/api/v5/support/announcements"


class OKXAnnouncementScanner:
    def __init__(
        self, bot, database, http: HttpClient | None = None, interval_seconds: int = 5
    ) -> None:
        self.bot = bot
        self.database = database
        self.http = http or HttpClient(timeout=10)
        self.interval_seconds = max(5, interval_seconds)
        self._owns_http = http is None
        self._baseline_done = False
        self._known_subscribers: set[int] = set()

    async def _fetch(self) -> list[dict]:
        payload = await self.http.get_json(
            API_URL, params={"page": "1"}, headers={"Accept-Language": "en-US"}
        )
        if not isinstance(payload, dict) or payload.get("code") != "0":
            raise RuntimeError("Unexpected OKX announcement API response")
        rows: list[dict] = []
        for page in payload.get("data", []):
            if not isinstance(page, dict):
                continue
            details = page.get("details")
            if isinstance(details, list):
                rows.extend(row for row in details if isinstance(row, dict))
            elif page.get("title") and page.get("url"):
                rows.append(page)
        return rows

    @staticmethod
    def _article(row: dict) -> Announcement | None:
        title = str(row.get("title") or "").strip()
        url = str(row.get("url") or "").strip()
        published_raw = row.get("pTime") or row.get("businessPTime")
        if not title or not url:
            return None
        try:
            stamp = int(published_raw) / 1000
            published = datetime.fromtimestamp(stamp, UTC).astimezone(PKT)
            published_text = published.strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OSError):
            published_text = "Time unavailable"
        lowered = title.lower()
        ann_type = str(row.get("annType") or "").lower()
        campaign = any(
            word in lowered or word in ann_type
            for word in ("campaign", "promotion", "competition", "rewards")
        )
        return Announcement("OKX", title, url, published_text, campaign)

    @staticmethod
    def _is_recent(item: Announcement, *, hours: int = 24) -> bool:
        try:
            published = datetime.strptime(item.published_at, "%Y-%m-%d %H:%M").replace(tzinfo=PKT)
        except ValueError:
            return True
        age = datetime.now(PKT) - published
        return timedelta(minutes=-5) <= age <= timedelta(hours=hours)

    async def _seen(self, key: str) -> bool:
        async with await self.database.connect() as db:
            cursor = await db.execute("SELECT 1 FROM notification_dedup WHERE dedup_key=?", (key,))
            return await cursor.fetchone() is not None

    async def _mark_seen(self, key: str, sent: bool) -> None:
        async with await self.database.connect() as db:
            await db.execute(
                """INSERT INTO notification_dedup(dedup_key,last_sent_at)
                   VALUES(?, CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END)
                   ON CONFLICT(dedup_key) DO UPDATE SET
                   last_sent_at=CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE last_sent_at END""",
                (key, int(sent), int(sent)),
            )
            await db.commit()

    async def _scan_once(self) -> None:
        rows = await self._fetch()
        subscribers = set(await self.database.get_subscribers())
        new_subscribers = subscribers - self._known_subscribers
        if not self._baseline_done or new_subscribers:
            target_chats = subscribers if not self._baseline_done else new_subscribers
            for row in rows:
                item = self._article(row)
                if item:
                    article_id = str(row.get("url") or row.get("pTime"))
                    if not self._is_recent(item):
                        for chat_id in target_chats:
                            await self._mark_seen(f"okx:{chat_id}:{article_id}", False)
            self._baseline_done = True
            logger.info(
                "OKX baseline updated: %d chats; recent articles remain eligible", len(target_chats)
            )

        self._known_subscribers = subscribers
        for row in rows:
            item = self._article(row)
            if item is None:
                continue
            article_id = item.url
            await self.database.save_announcement(
                "okx", article_id, item.title, item.url, item.published_at, item.campaign
            )
            message = (
                f"{announcement_heading(item)}\n\n"
                f"{html.escape(item.title)}\n\n🕒 {item.published_at}\n"
                f'<a href="{html.escape(item.url, quote=True)}">Open link</a>'
            )
            for chat_id in subscribers:
                key = f"okx:{chat_id}:{article_id}"
                if await self._seen(key):
                    continue
                try:
                    await self.bot.send_message(
                        chat_id=chat_id,
                        text=message,
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                    )
                except Exception:
                    logger.exception("OKX announcement send failed for chat %s", chat_id)
                    continue
                await self._mark_seen(key, True)
                logger.info("Sent OKX announcement: article=%s chat=%s", article_id, chat_id)

    async def run(self) -> None:
        try:
            while True:
                try:
                    await self._scan_once()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("OKX announcement scanner failed")
                await asyncio.sleep(self.interval_seconds)
        finally:
            if self._owns_http:
                await self.http.close()
