from app.markets.pairs import split_pair


def test_default_quote_is_usdt() -> None:
    assert split_pair("BTC") == ("BTC", "USDT")


def test_explicit_quote_formats_are_accepted() -> None:
    assert split_pair("btc usdc") == ("BTC", "USDC")
    assert split_pair("BTC/USDC") == ("BTC", "USDC")
    assert split_pair("BTC-USDC") == ("BTC", "USDC")
    assert split_pair("BTC_USDC") == ("BTC", "USDC")


def test_invalid_pair_is_rejected() -> None:
    import pytest

    with pytest.raises(ValueError):
        split_pair("BTC/USDC/ETH")
