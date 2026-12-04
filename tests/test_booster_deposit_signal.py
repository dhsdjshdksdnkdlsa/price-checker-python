from types import SimpleNamespace

import pytest

from app.blockchain.address_scanner import BscAddressScanner, WATCHED_ADDRESSES


class FakeDatabase:
    async def get_subscribers(self):
        return [-4001]


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)


class FakeMarket:
    async def price_by_contract(self, contract):
        return 2.5


@pytest.mark.asyncio
async def test_booster_deposit_signal_uses_contract_price_and_validates_recipient() -> None:
    bot = FakeBot()
    scanner = BscAddressScanner(
        FakeDatabase(), "", "", bot=bot, market_service=FakeMarket()
    )
    row = {
        "to": WATCHED_ADDRESSES["booster"],
        "contractAddress": "0x" + "a" * 40,
        "tokenSymbol": "TOK",
        "tokenName": "Sample Token",
        "value": "1000000",
        "tokenDecimal": "6",
    }
    await scanner._send_booster_deposit_signal(row)
    assert len(bot.sent) == 1
    assert "Deposited: 1 TOK" in bot.sent[0]["text"]
    assert "Est. Value: $2.50" in bot.sent[0]["text"]

    row["to"] = "0x" + "b" * 40
    await scanner._send_booster_deposit_signal(row)
    assert len(bot.sent) == 1
