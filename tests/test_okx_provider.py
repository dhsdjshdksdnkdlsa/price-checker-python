from app.markets.okx import OKXSpotProvider


class _Http:
    async def get_json(self, url, params=None):
        if url.endswith("/ticker"):
            return {
                "data": [
                    {
                        "last": "51136.2",
                        "open24h": "52000",
                        "volCcy24h": "1790006589.85",
                        "high24h": "55063.2",
                        "low24h": "50100",
                    }
                ]
            }
        return {"data": [["0", "51496.7", "0", "0", "0", "0", "51719248.8"]]}


async def test_okx_populates_24h_change_from_open_price():
    snapshot = await OKXSpotProvider(_Http()).lookup("BTC")

    assert snapshot is not None
    assert snapshot.price == 51136.2
    assert snapshot.change_24h is not None
    assert round(snapshot.change_24h, 2) == round((51136.2 - 52000) / 52000 * 100, 2)
    assert snapshot.change_1h is not None
    assert snapshot.source == "OKX"
