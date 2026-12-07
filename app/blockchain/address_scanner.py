import asyncio
import html
import json
import logging
import re
from decimal import Decimal, InvalidOperation

from app.blockchain.bsc import BscRpc
from app.blockchain.bsc_websocket import BscWebSocketWakeup
from app.blockchain.bscscan import BscScanClient

logger = logging.getLogger(__name__)

TGE_WALLET_ADDRESS = "0x46c84F9493aCB866a8465B0EB16AE2da1E404922"
WATCHED_ADDRESSES = {
    "alpha_airdrop": "0x73D8bD54F7Cf5FAb43fE4Ef40A62D390644946Db",
    "alpha_tge": TGE_WALLET_ADDRESS,
    "binance_wallet": TGE_WALLET_ADDRESS,
    "booster": "0x317Cd61fa24e2E4068b4C47Bd58D5fC9f4E7A12b",
}


class BscAddressScanner:
    """Stores watched BSC address history and emits Booster incoming-deposit signals."""

    def __init__(
        self,
        database,
        rpc_url: str,
        bscscan_key: str,
        interval_seconds: int = 20,
        bot=None,
        market_service=None,
        ws_url: str = "",
        alpha_airdrop_lifecycle=None,
        bsctrace_api_key: str = "",
        bsctrace_history_lookback_blocks: int = 1_000_000,
    ) -> None:
        self.database = database
        self.rpc = BscRpc(rpc_url) if rpc_url else None
        self.explorer = (
            BscScanClient(
                bscscan_key,
                bsctrace_api_key=bsctrace_api_key,
                history_lookback_blocks=bsctrace_history_lookback_blocks,
            )
            if (bscscan_key or bsctrace_api_key)
            else None
        )
        self.interval_seconds = (
            max(30, interval_seconds) if bsctrace_api_key else max(15, interval_seconds)
        )
        self.bot = bot
        self.market_service = market_service
        self.alpha_airdrop_lifecycle = alpha_airdrop_lifecycle
        self.ws_url = ws_url
        self._ws_event = asyncio.Event()

    @staticmethod
    def _token_amount(row: dict) -> Decimal | None:
        try:
            value = Decimal(str(row["value"]))
            decimals = int(row.get("tokenDecimal", "0"))
            return value / (Decimal(10) ** decimals)
        except (KeyError, InvalidOperation, TypeError, ValueError):
            return None

    async def _send_booster_deposit_signal(self, row: dict) -> None:
        if self.bot is None:
            return
        address = WATCHED_ADDRESSES["booster"].lower()
        if str(row.get("to", "")).lower() != address:
            return
        contract = str(row.get("contractAddress") or "")
        if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
            return
        symbol = str(row.get("tokenSymbol") or "").strip()
        if not symbol:
            return
        token_name = html.escape(str(row.get("tokenName") or symbol))
        token_symbol = html.escape(symbol)
        amount_value = self._token_amount(row)
        amount = (
            f"{amount_value:,.8f}".rstrip("0").rstrip(".") if amount_value is not None else "N/A"
        )
        price = (
            await self.market_service.price_by_contract(contract)
            if self.market_service is not None
            else None
        )
        estimated = (
            f"${amount_value * Decimal(str(price)):,.2f}"
            if amount_value is not None and price is not None
            else "N/A"
        )
        message = (
            "🚨 Binance Booster — Early Signal Detected 🚨\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Details :\n\n"
            f"🪙 Token: {token_name} ({token_symbol})\n"
            f"📦 Deposited: {amount} {token_symbol}\n"
            f"💵 Est. Value: {estimated}\n"
            f"📄 Contract: <code>{html.escape(contract)}</code>\n\n"
            f'🔍 <a href="https://bscscan.com/token/{contract}">Verify on BSCscan</a>'
        )
        for chat_id in await self.database.get_subscribers():
            try:
                await self.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
            except Exception:
                logger.exception("Booster early deposit signal failed for chat %s", chat_id)

    async def _store(
        self,
        address_key: str,
        address: str,
        event_type: str,
        rows: list[dict],
        notify_alpha_tokens: bool = True,
    ) -> int:
        inserted = 0
        alpha_token_signals = []
        async with await self.database.connect() as db:
            for row in rows:
                tx_hash = str(row.get("hash") or "").lower()
                if not tx_hash:
                    continue
                try:
                    block = int(row.get("blockNumber", "0"))
                except (TypeError, ValueError):
                    block = 0
                stored_type = event_type
                if event_type == "token_transfer" and row.get("logIndex") is not None:
                    stored_type = f"token_transfer:{row['logIndex']}"
                cursor = await db.execute(
                    """INSERT OR IGNORE INTO chain_events
                       (watched_address,tx_hash,event_type,block_number,payload)
                       VALUES(?,?,?,?,?)""",
                    (
                        address.lower(),
                        tx_hash,
                        stored_type,
                        block,
                        json.dumps(row, separators=(",", ":"), sort_keys=True),
                    ),
                )
                if cursor.rowcount:
                    inserted += 1
                    if (
                        notify_alpha_tokens
                        and address_key == "alpha_airdrop"
                        and event_type == "token_transfer"
                        and str(row.get("to", "")).lower() == address.lower()
                        and (self._token_amount(row) or Decimal("0")) > 0
                    ):
                        alpha_token_signals.append(row)
            await db.commit()
        for row in alpha_token_signals:
            if self.alpha_airdrop_lifecycle is not None:
                await self.alpha_airdrop_lifecycle.notify_token_contract(
                    str(row.get("contractAddress") or ""),
                    str(row.get("tokenSymbol") or row.get("tokenName") or "N/A"),
                    "BSC",
                )
        if inserted:
            logger.info("Stored %d new %s events for %s", inserted, event_type, address_key)
        return inserted

    async def _scan_address(self, name: str, address: str) -> None:
        if self.rpc is None or self.explorer is None:
            return
        cursor, baseline_complete = await self.database.get_scanner_cursor(name)
        if not baseline_complete or cursor is None:
            latest = await self.rpc.get_latest_block()
            if name in {"alpha_airdrop", "alpha_tge"}:
                normal, token = await asyncio.gather(
                    self.explorer.normal_transactions(address, 0),
                    self.explorer.token_transfers(address, 0),
                )
                await self._store(name, address, "native_tx", normal, notify_alpha_tokens=False)
                await self._store(name, address, "token_transfer", token, notify_alpha_tokens=False)
            await self.database.set_scanner_cursor(name, latest + 1, True)
            logger.info("Established BSC baseline for %s at block %d", name, latest)
            return

        if self.explorer.bsctrace_api_key:
            normal, token = await self.explorer.address_transfers(address, cursor)
        else:
            normal, token = await asyncio.gather(
                self.explorer.normal_transactions(address, cursor),
                self.explorer.token_transfers(address, cursor),
            )
        await self._store(name, address, "native_tx", normal)
        await self._store(name, address, "token_transfer", token)
        blocks = []
        for row in (*normal, *token):
            try:
                blocks.append(int(row.get("blockNumber", "0")))
            except (TypeError, ValueError):
                continue
        latest_seen = max(blocks, default=cursor - 1)
        if latest_seen >= cursor:
            await self.database.set_scanner_cursor(name, latest_seen + 1, True)

    async def _scan_all(self) -> None:
        scanned_addresses = set()
        for name, address in WATCHED_ADDRESSES.items():
            normalized_address = address.lower()
            if normalized_address in scanned_addresses:
                logger.debug("Skipping duplicate BSC watch address alias: %s", name)
                continue
            scanned_addresses.add(normalized_address)
            try:
                await self._scan_address(name, address)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("BSC scan failed for %s", name)

    async def run(self) -> None:
        if self.rpc is None or self.explorer is None:
            logger.warning(
                "BSC scanner disabled: configure BSC_RPC_URL and either "
                "BSCTRACE_API_KEY (recommended) or a paid BSCSCAN_API_KEY"
            )
            await asyncio.Future()
            return
        if self.explorer.bsctrace_api_key:
            logger.info(
                "Using NodeReal BSCTrace for BSC address history "
                "(initial lookback: %d blocks)",
                self.explorer.history_lookback_blocks,
            )
        websocket_task = None
        if self.ws_url:
            websocket_task = asyncio.create_task(
                BscWebSocketWakeup(self.ws_url, self._ws_event).run(),
                name="bsc-websocket-wakeup",
            )
        loop = asyncio.get_running_loop()
        last_scan = loop.time()
        try:
            await self._scan_all()
            while True:
                if websocket_task is None:
                    await asyncio.sleep(self.interval_seconds)
                else:
                    try:
                        await asyncio.wait_for(self._ws_event.wait(), timeout=self.interval_seconds)
                    except TimeoutError:
                        pass
                    self._ws_event.clear()
                    elapsed = loop.time() - last_scan
                    minimum_interval = (
                        self.interval_seconds
                        if self.explorer.bsctrace_api_key
                        else 5
                    )
                    if elapsed < minimum_interval:
                        await asyncio.sleep(minimum_interval - elapsed)
                await self._scan_all()
                last_scan = loop.time()
        finally:
            if websocket_task is not None:
                websocket_task.cancel()
                await asyncio.gather(websocket_task, return_exceptions=True)
