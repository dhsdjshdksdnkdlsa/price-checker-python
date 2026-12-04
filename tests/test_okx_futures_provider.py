from app.markets.okx_futures import OKXFuturesProvider


class _Http:
    async def get_json(self, url, params=None):
        if url.endswith("/ticker"):
            return {
                "data": [
                    {
                        "last": "51177.4",
                        "open24h": "52000",
                        "volCcy24h": "414816.7941",
                        "high24h": "55029.5",
                        "low24h": "50068",
                    }
                ]
            }
        return {"data": [["0", "51470.6", "0", "0", "0", "0", "14878.9662"]]}


async def test_okx_perpetual_populates_24h_change_from_open_price():
    snapshot = await OKXFuturesProvider(_Http()).lookup("BTC")

    assert snapshot is not None
    assert snapshot.price == 51177.4
    assert snapshot.change_24h is not None
    assert round(snapshot.change_24h, 2) == round((51177.4 - 52000) / 52000 * 100, 2)
    assert snapshot.change_1h is not None
    assert snapshot.source == "OKX Perpetual"
    assert snapshot.market_type == "perpetual"
