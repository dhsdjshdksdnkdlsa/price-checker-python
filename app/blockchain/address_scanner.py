import asyncio
import json
import logging

from app.blockchain.bsc import BscRpc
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
    """Stores address transactions for downstream campaign-specific correlators.

    This scanner deliberately does not turn arbitrary transfers into public alerts.
    Campaign processors must verify token, campaign metadata and lifecycle separately.
    """

    def __init__(self, database, rpc_url: str, bscscan_key: str,
                 interval_seconds: int = 20) -> None:
        self.database = database
        self.rpc = BscRpc(rpc_url) if rpc_url else None
        self.explorer = BscScanClient(bscscan_key) if bscscan_key else None
        self.interval_seconds = max(15, interval_seconds)

    async def _store(self, address_key: str, address: str,
                     event_type: str, rows: list[dict]) -> int:
        inserted = 0
        async with await self.database.connect() as db:
            for row in rows:
                tx_hash = str(row.get("hash") or "").lower()
                if not tx_hash:
                    continue
                try:
                    block = int(row.get("blockNumber", "0"))
                except (TypeError, ValueError):
                    block = 0
                cursor = await db.execute(
                    """INSERT OR IGNORE INTO chain_events
                       (watched_address,tx_hash,event_type,block_number,payload)
                       VALUES(?,?,?,?,?)""",
                    (address.lower(), tx_hash, event_type, block,
                     json.dumps(row, separators=(",", ":"), sort_keys=True)),
                )
                inserted += cursor.rowcount
            await db.commit()
        if inserted:
            logger.info("Stored %d new %s events for %s", inserted, event_type, address_key)
        return inserted

    async def _scan_address(self, name: str, address: str) -> None:
        if self.rpc is None or self.explorer is None:
            return
        cursor, baseline_complete = await self.database.get_scanner_cursor(name)
        if not baseline_complete or cursor is None:
            latest = await self.rpc.get_latest_block()
            await self.database.set_scanner_cursor(name, latest + 1, True)
            logger.info("Established BSC baseline for %s at block %d", name, latest)
            return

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

    async def run(self) -> None:
        if self.rpc is None or self.explorer is None:
            logger.warning(
                "BSC scanner disabled: configure both BSC_RPC_URL and BSCSCAN_API_KEY"
            )
            await asyncio.Future()
            return
        while True:
            for name, address in WATCHED_ADDRESSES.items():
                try:
                    await self._scan_address(name, address)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("BSC scan failed for %s", name)
            await asyncio.sleep(self.interval_seconds)
