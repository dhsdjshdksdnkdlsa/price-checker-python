from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import commands
from app.markets.models import MarketSnapshot


class FakeMessage:
    def __init__(self) -> None:
        self.reply_text = AsyncMock()


class FakeMarketService:
    def __init__(self) -> None:
        self.spot_calls: list[str] = []
        self.futures_calls: list[str] = []

    async def spot(self, pair: str) -> MarketSnapshot:
        self.spot_calls.append(pair)
        base, quote = pair.split("/")
        return MarketSnapshot(
            symbol=base,
            price=100,
            source="Binance",
            quote_asset=quote,
        )

    async def futures(self, pair: str) -> MarketSnapshot:
        self.futures_calls.append(pair)
        base, quote = pair.split("/")
        return MarketSnapshot(
            symbol=base,
            price=100,
            source="Binance Futures",
            market_type="perpetual",
            quote_asset=quote,
        )


@pytest.mark.asyncio
async def test_coin_accepts_explicit_quote_asset(monkeypatch) -> None:
    service = FakeMarketService()
    monkeypatch.setattr(commands, "_market_service", lambda _context: service)
    message = FakeMessage()
    update = SimpleNamespace(effective_message=message)
    context = SimpleNamespace(args=["BTC", "USDC"])

    await commands.coin_command(update, context)

    assert service.spot_calls == ["BTC/USDC"]
    assert "BTC / USDC" in message.reply_text.await_args.args[0]
    assert "Source: Binance" in message.reply_text.await_args.args[0]


@pytest.mark.asyncio
async def test_coin_defaults_to_usdt_and_preserves_quantity(monkeypatch) -> None:
    service = FakeMarketService()
    monkeypatch.setattr(commands, "_market_service", lambda _context: service)
    message = FakeMessage()
    update = SimpleNamespace(effective_message=message)
    context = SimpleNamespace(args=["5", "BTC"])

    await commands.coin_command(update, context)

    assert service.spot_calls == ["BTC/USDT"]
    assert "5 BTC" in message.reply_text.await_args.args[0]


@pytest.mark.asyncio
async def test_prep_uses_the_requested_futures_pair(monkeypatch) -> None:
    service = FakeMarketService()
    monkeypatch.setattr(commands, "_market_service", lambda _context: service)
    message = FakeMessage()
    update = SimpleNamespace(effective_message=message)
    context = SimpleNamespace(args=["BTC", "USDC"])

    await commands.prep_command(update, context)

    assert service.futures_calls == ["BTC/USDC"]
    assert "BTC / USDC" in message.reply_text.await_args.args[0]


@pytest.mark.asyncio
async def test_coin_resolves_concatenated_pair_from_exchange_catalogue(monkeypatch) -> None:
    service = FakeMarketService()
    monkeypatch.setattr(commands, "_market_service", lambda _context: service)

    class FakeDatabase:
        async def resolve_market_pair(self, raw_pair: str):
            assert raw_pair == "BTCUSDC"
            return ("BTC", "USDC")

    message = FakeMessage()
    update = SimpleNamespace(effective_message=message)
    context = SimpleNamespace(
        args=["BTCUSDC"],
        application=SimpleNamespace(bot_data={"database": FakeDatabase()}),
    )

    await commands.coin_command(update, context)

    assert service.spot_calls == ["BTC/USDC"]
    assert "BTC / USDC" in message.reply_text.await_args.args[0]
