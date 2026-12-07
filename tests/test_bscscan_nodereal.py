from app.blockchain.bscscan import BscScanClient


def test_nodereal_transfer_is_normalized_to_etherscan_shape() -> None:
    item = {
        "category": "20",
        "blockNum": "0x10",
        "from": "0x" + "1" * 40,
        "to": "0x" + "2" * 40,
        "value": "0xde0b6b3a7640000",
        "asset": "TST",
        "hash": "0x" + "a" * 64,
        "contractAddress": "0x" + "3" * 40,
        "decimal": "18",
        "blockTimestamp": 1700000000,
        "receiptsStatus": 1,
    }

    row = BscScanClient._normalize_nodereal_transfer(item, "20")

    assert row["blockNumber"] == "16"
    assert row["value"] == "1000000000000000000"
    assert row["timeStamp"] == "1700000000"
    assert row["tokenSymbol"] == "TST"
    assert row["tokenDecimal"] == "18"
    assert row["contractAddress"] == item["contractAddress"]
    assert row["txreceipt_status"] == "1"
    assert row["logIndex"]


def test_nodereal_native_transfer_is_normalized() -> None:
    item = {
        "category": "external",
        "blockNum": "0x20",
        "from": "0x" + "1" * 40,
        "to": "0x" + "2" * 40,
        "value": "0x56bc75e2d63100000",
        "asset": "BNB",
        "hash": "0x" + "b" * 64,
        "blockTimestamp": 1700000001,
        "receiptsStatus": 1,
    }

    row = BscScanClient._normalize_nodereal_transfer(item, "external")

    assert row["blockNumber"] == "32"
    assert row["value"] == str(int("56bc75e2d63100000", 16))
    assert row["timeStamp"] == "1700000001"
    assert row["from"] == item["from"]
    assert row["to"] == item["to"]
