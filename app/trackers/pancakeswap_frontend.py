import asyncio
import hashlib
import json
import logging
from urllib.parse import urlparse

from app.trackers.binance_wallet_parser import BinanceWalletCampaignParser
from app.trackers.alpha_tge_source import AlphaTgeCampaignParser

logger = logging.getLogger(__name__)
START_URL = "https://pancakeswap.finance/swap?chain=bsc"
PREACCESS_URL = "https://pi.pancakeswap.finance/"


class PancakeSwapFrontendMonitor:
    """Captures real JSON network responses initiated by the PancakeSwap frontend.

    No wallet is connected and no transaction is submitted. This is a read-only
    browser session used to discover the frontend's live campaign data requests.
    """

    def __init__(
        self, database, interval_seconds: int = 30, alpha_tge_lifecycle=None, market_service=None
    ) -> None:
        self.database = database
        self.interval_seconds = max(15, interval_seconds)
        self._capture_tasks: set[asyncio.Task] = set()
        self._baseline_done = False
        self.campaign_parser = BinanceWalletCampaignParser(database)
        self.alpha_tge_parser = (
            AlphaTgeCampaignParser(database, alpha_tge_lifecycle, market_service)
            if alpha_tge_lifecycle is not None and market_service is not None
            else None
        )

    async def _capture(self, response) -> None:
        request = response.request
        if request.resource_type not in {"xhr", "fetch"}:
            return
        content_type = response.headers.get("content-type", "").lower()
        if "json" not in content_type:
            return
        try:
            payload = await response.json()
        except Exception:
            return
        if not isinstance(payload, (dict, list)):
            return
        request_url = response.url
        parsed = urlparse(request_url)
        if not parsed.scheme.startswith("http"):
            return
        record = {
            "request_method": request.method,
            "request_body": request.post_data,
            "response_status": response.status,
            "response_payload": payload,
        }
        serialized = json.dumps(record, separators=(",", ":"), sort_keys=True, default=str)
        digest = hashlib.sha256((request_url + serialized).encode("utf-8")).hexdigest()
        try:
            inserted = await self.database.save_source_response(
                "pancakeswap_frontend", request_url, digest, record
            )
            if inserted:
                logger.info(
                    "Captured PancakeSwap frontend JSON response: %s (%s)",
                    parsed.netloc,
                    request.method,
                )
            try:
                page_url = response.frame.url
            except Exception:
                page_url = START_URL
            await self.campaign_parser.process_response(
                request_url, page_url, payload, notify=self._baseline_done
            )
            if self.alpha_tge_parser is not None:
                await self.alpha_tge_parser.process_response(
                    request_url, payload, notify=self._baseline_done
                )
        except Exception:
            logger.exception("Could not persist PancakeSwap response")

    def _on_response(self, response) -> None:
        task = asyncio.create_task(self._capture(response))
        self._capture_tasks.add(task)
        task.add_done_callback(self._capture_tasks.discard)

    async def _open_pre_access_route(self, page) -> None:
        try:
            links = await page.locator("a").evaluate_all(
                """els => els.map(a => ({
                    text: (a.innerText || a.textContent || '').trim(),
                    href: a.href || ''
                }))"""
            )
        except Exception:
            return
        for link in links:
            label = str(link.get("text", "")).lower()
            href = str(link.get("href", ""))
            host = urlparse(href).netloc.lower()
            owned_host = host == "pancakeswap.finance" or host.endswith(".pancakeswap.finance")
            is_preaccess = (
                host == "pi.pancakeswap.finance"
                or "pre-access" in label
                or "preaccess" in href.lower()
            )
            if not is_preaccess or (host and not owned_host):
                continue
            try:
                await page.goto(href, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(8000)
                logger.info("Opened PancakeSwap Pre-Access frontend route")
                return
            except Exception:
                logger.exception("Could not open PancakeSwap Pre-Access route")
        if urlparse(page.url).netloc.lower() != "pi.pancakeswap.finance":
            try:
                await page.goto(PREACCESS_URL, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(8000)
                logger.info("Opened PancakeSwap Pre-Access portal directly")
            except Exception:
                logger.exception("Could not open PancakeSwap Pre-Access portal")

    async def run(self) -> None:
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            logger.error("PancakeSwap frontend monitor requires Playwright")
            await asyncio.Future()
            return

        async with async_playwright() as playwright:
            try:
                browser = await playwright.chromium.launch(
                    headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"]
                )
            except Exception:
                logger.exception(
                    "Chromium is unavailable. Install it with: playwright install chromium"
                )
                await asyncio.Future()
                return

            try:
                context = await browser.new_context(
                    viewport={"width": 1440, "height": 1000},
                    locale="en-US",
                )
                page = await context.new_page()
                page.on("response", self._on_response)
                await page.goto(START_URL, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_timeout(8000)
                await self._open_pre_access_route(page)
                await page.wait_for_timeout(8000)
                if self._capture_tasks:
                    await asyncio.gather(*self._capture_tasks, return_exceptions=True)
                self._baseline_done = True
                logger.info("PancakeSwap frontend baseline completed")
                while True:
                    await page.wait_for_timeout(self.interval_seconds * 1000)
                    try:
                        await page.reload(wait_until="domcontentloaded", timeout=60000)
                        await page.wait_for_timeout(5000)
                        await self._open_pre_access_route(page)
                    except Exception:
                        logger.exception("PancakeSwap frontend refresh failed")
            finally:
                if self._capture_tasks:
                    await asyncio.gather(*self._capture_tasks, return_exceptions=True)
                await browser.close()
