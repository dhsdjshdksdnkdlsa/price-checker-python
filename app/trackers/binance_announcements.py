import asyncio
import html
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.services.http import HttpClient
from app.trackers.announcements import Announcement, announcement_heading
from app.trackers.binance_alpha_airdrop_source import (
    campaign_status,
    parse_alpha_airdrop_article,
)
from app.trackers.binance_booster_source import booster_status, parse_booster_article

logger = logging.getLogger(__name__)
PKT = ZoneInfo("Asia/Karachi")
BASE = "https://www.binance.com"
LIST_URL = BASE + "/bapi/apex/v1/public/apex/cms/article/list/query"
CATALOGS = (49, 93)


class BinanceAnnouncementScanner:
    def __init__(
        self,
        bot,
        database,
        http: HttpClient | None = None,
        interval_seconds: int = 5,
        alpha_lifecycle=None,
        booster_lifecycle=None,
        market_service=None,
    ) -> None:
        self.bot = bot
        self.database = database
        self.http = http or HttpClient(timeout=10)
        self.interval_seconds = max(5, interval_seconds)
        self._owns_http = http is None
        self._catalog_baseline_done: set[int] = set()
        self._chat_catalog_baselines: dict[int, set[int]] = {}
        self.alpha_lifecycle = alpha_lifecycle
        self.booster_lifecycle = booster_lifecycle
        self.market_service = market_service
        self._article_checked_at: dict[str, float] = {}
        self._booster_article_checked_at: dict[str, float] = {}
        self._usdc_price = None
        self._usdc_price_checked_at = 0.0

    async def _fetch_catalog(self, catalog_id: int) -> list[dict]:
        payload = await self.http.get_json(
            LIST_URL,
            params={"type": "1", "catalogId": str(catalog_id), "pageNo": "1", "pageSize": "20"},
            headers={
                "Referer": "https://www.binance.com/en/support/announcement",
                "Accept-Language": "en",
                "lang": "en",
            },
        )
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if not isinstance(data, dict):
            return []
        rows = data.get("articles")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
        flattened = []
        for catalog in data.get("catalogs", []):
            if not isinstance(catalog, dict):
                continue
            articles = catalog.get("articles")
            if isinstance(articles, list):
                flattened.extend(row for row in articles if isinstance(row, dict))
            elif catalog.get("title") or catalog.get("code"):
                flattened.append(catalog)
        return flattened

    @staticmethod
    def _article(row: dict, catalog_id: int) -> Announcement | None:
        code = str(row.get("code") or row.get("id") or "")
        title = str(row.get("title") or "").strip()
        if not code or not title:
            return None
        url = str(row.get("url") or "")
        if not url.startswith("http"):
            url = f"{BASE}/en/support/announcement/{code}"
        raw_time = row.get("releaseDate", row.get("publishTime", row.get("createdAt")))
        try:
            stamp = int(raw_time)
            if stamp > 10**12:
                stamp //= 1000
            published = datetime.fromtimestamp(stamp, UTC).astimezone(PKT)
            published_text = published.strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OSError):
            published_text = "Time unavailable"
        lowered = title.lower()
        campaign = catalog_id == 93 or any(
            word in lowered for word in ("campaign", "promotion", "competition", "rewards hub")
        )
        return Announcement("Binance", title, url, published_text, campaign)

    @staticmethod
    def _is_recent(item: Announcement, *, hours: int = 24) -> bool:
        """Allow recent posts through a cold-start baseline after a restart."""
        try:
            published = datetime.strptime(item.published_at, "%Y-%m-%d %H:%M").replace(tzinfo=PKT)
        except ValueError:
            return True
        age = datetime.now(PKT) - published
        return timedelta(minutes=-5) <= age <= timedelta(hours=hours)

    async def _process_alpha_airdrop_articles(
        self, rows_with_catalog: list[tuple[dict, int]]
    ) -> None:
        if self.alpha_lifecycle is None:
            return
        loop = asyncio.get_running_loop()
        for row, catalog_id in rows_with_catalog:
            title = str(row.get("title") or "")
            if "alpha" not in title.lower() or "airdrop" not in title.lower():
                continue
            code = str(row.get("code") or row.get("id") or "")
            if not code:
                continue
            checked = self._article_checked_at.get(code, 0)
            if loop.time() - checked < 30:
                continue
            self._article_checked_at[code] = loop.time()
            article = self._article(row, catalog_id)
            if article is None:
                continue
            try:
                html = await self.http.get_text(
                    article.url,
                    headers={"Referer": "https://www.binance.com/en/support/announcement"},
                )
                item = parse_alpha_airdrop_article(title, html)
                if item is None:
                    continue
                await self.alpha_lifecycle.ingest(
                    code,
                    item,
                    campaign_status(item),
                    notify=(catalog_id in self._catalog_baseline_done or self._is_recent(article)),
                )
            except Exception:
                logger.exception("Could not parse Binance Alpha airdrop article %s", code)

    async def _process_booster_articles(self, rows_with_catalog: list[tuple[dict, int]]) -> None:
        if self.booster_lifecycle is None or self.market_service is None:
            return
        loop = asyncio.get_running_loop()
        for row, _catalog_id in rows_with_catalog:
            title = str(row.get("title") or "")
            if "booster" not in title.lower():
                continue
            code = str(row.get("code") or row.get("id") or "")
            if not code:
                continue
            checked = self._booster_article_checked_at.get(code, 0)
            if loop.time() - checked < 30:
                continue
            self._booster_article_checked_at[code] = loop.time()
            article = self._article(row, 93)
            if article is None:
                continue
            try:
                html = await self.http.get_text(
                    article.url,
                    headers={"Referer": "https://www.binance.com/en/support/announcement"},
                )
                if (
                    self._usdc_price_checked_at == 0
                    or loop.time() - self._usdc_price_checked_at >= 30
                ):
                    stablecoin = await self.market_service.spot("USDC")
                    self._usdc_price = stablecoin.price if stablecoin else None
                    self._usdc_price_checked_at = loop.time()
                from decimal import Decimal

                campaign = parse_booster_article(
                    title,
                    html,
                    article.url,
                    Decimal(str(self._usdc_price)) if self._usdc_price is not None else None,
                )
                if campaign is None:
                    continue
                status = booster_status(campaign)
                if status == "pending":
                    continue
                await self.booster_lifecycle.ingest(
                    code,
                    campaign,
                    status,
                    notify=(_catalog_id in self._catalog_baseline_done or self._is_recent(article)),
                )
            except Exception:
                logger.exception("Could not parse Binance Booster article %s", code)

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
        batches = await asyncio.gather(
            *(self._fetch_catalog(cid) for cid in CATALOGS), return_exceptions=True
        )
        rows_by_catalog: dict[int, list[dict]] = {}
        rows_with_catalog: list[tuple[dict, int]] = []
        for catalog_id, batch in zip(CATALOGS, batches):
            if isinstance(batch, Exception):
                logger.warning("Binance announcement catalog %s failed: %s", catalog_id, batch)
                continue
            rows_by_catalog[catalog_id] = batch
            rows_with_catalog.extend((row, catalog_id) for row in batch)

        await self._process_alpha_airdrop_articles(rows_with_catalog)
        await self._process_booster_articles(rows_with_catalog)

        subscribers = set(await self.database.get_subscribers())
        if not subscribers:
            logger.warning("Binance announcements fetched but there are no active subscribers")
        else:
            logger.info(
                "Binance announcement scan: %d subscribers; %s",
                len(subscribers),
                ", ".join(
                    f"catalog {cid}: {len(rows)} articles" for cid, rows in rows_by_catalog.items()
                )
                or "no catalog rows",
            )

        for catalog_id, rows in rows_by_catalog.items():
            first_catalog_scan = catalog_id not in self._catalog_baseline_done
            self._catalog_baseline_done.add(catalog_id)
            for chat_id in subscribers:
                chat_baselines = self._chat_catalog_baselines.setdefault(chat_id, set())
                if catalog_id not in chat_baselines:
                    baseline_count = 0
                    recent_count = 0
                    for row in rows:
                        item = self._article(row, catalog_id)
                        if item:
                            code = str(row.get("code") or row.get("id"))
                            if self._is_recent(item):
                                recent_count += 1
                            else:
                                await self._mark_seen(f"binance:{chat_id}:{code}", False)
                                baseline_count += 1
                    chat_baselines.add(catalog_id)
                    logger.info(
                        "Binance catalog %s baseline for chat %s: "
                        "%d older skipped, %d recent eligible",
                        catalog_id,
                        chat_id,
                        baseline_count,
                        recent_count,
                    )
            if first_catalog_scan and not rows:
                logger.warning("Binance catalog %s returned zero articles", catalog_id)

        for catalog_id, rows in rows_by_catalog.items():
            for row in rows:
                item = self._article(row, catalog_id)
                if item is None:
                    continue
                code = str(row.get("code") or row.get("id"))
                await self.database.save_announcement(
                    "binance", code, item.title, item.url, item.published_at, item.campaign
                )
                message = (
                    f"{announcement_heading(item)}\n\n"
                    f"{html.escape(item.title)}\n\n🕒 {item.published_at}\n"
                    f'<a href="{html.escape(item.url, quote=True)}">Open link</a>'
                )
                for chat_id in subscribers:
                    key = f"binance:{chat_id}:{code}"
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
                        logger.exception(
                            "Binance announcement send failed: catalog=%s article=%s chat=%s",
                            catalog_id,
                            code,
                            chat_id,
                        )
                        continue
                    await self._mark_seen(key, True)
                    logger.info(
                        "Sent Binance announcement: catalog=%s article=%s chat=%s",
                        catalog_id,
                        code,
                        chat_id,
                    )

    async def run(self) -> None:
        try:
            while True:
                try:
                    await self._scan_once()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Binance announcement scanner failed")
                await asyncio.sleep(self.interval_seconds)
        finally:
            if self._owns_http:
                await self.http.close()
