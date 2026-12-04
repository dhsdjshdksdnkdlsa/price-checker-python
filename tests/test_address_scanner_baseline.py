from app.blockchain.address_scanner import BscAddressScanner, WATCHED_ADDRESSES
from app.storage.database import Database


class _Lifecycle:
    def __init__(self):
        self.detected = []

    async def notify_token_contract(self, contract, symbol, network):
        self.detected.append((contract, symbol, network))


def _transfer(tx_hash):
    return {
        "hash": tx_hash,
        "blockNumber": "100",
        "logIndex": "0",
        "to": WATCHED_ADDRESSES["alpha_airdrop"],
        "contractAddress": "0x" + "a" * 40,
        "tokenSymbol": "EXM",
        "tokenName": "Example",
        "tokenDecimal": "18",
        "value": "1000000000000000000",
    }


async def test_initial_history_baseline_does_not_emit_old_token_alerts(tmp_path):
    database = Database(str(tmp_path / "scanner.sqlite3"))
    await database.initialize()
    lifecycle = _Lifecycle()
    scanner = BscAddressScanner(
        database, "", "", alpha_airdrop_lifecycle=lifecycle
    )

    await scanner._store(
        "alpha_airdrop",
        WATCHED_ADDRESSES["alpha_airdrop"],
        "token_transfer",
        [_transfer("0x" + "1" * 64)],
        notify_alpha_tokens=False,
    )
    assert lifecycle.detected == []

    await scanner._store(
        "alpha_airdrop",
        WATCHED_ADDRESSES["alpha_airdrop"],
        "token_transfer",
        [_transfer("0x" + "2" * 64)],
    )
    assert lifecycle.detected == [
        ("0x" + "a" * 40, "EXM", "BSC")
    ]
