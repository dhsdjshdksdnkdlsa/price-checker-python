import httpx


class BscScanClient:
    BASE = "https://api.etherscan.io/v2/api"

    def __init__(self, api_key: str, timeout: float = 15.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def _request(self, **params) -> list[dict]:
        if not self.api_key:
            raise RuntimeError("BSCSCAN_API_KEY is not configured")
        query = {
            "chainid": "56",
            "apikey": self.api_key,
            **params,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(self.BASE, params=query)
            response.raise_for_status()
            payload = response.json()
        result = payload.get("result")
        if isinstance(result, list):
            return [row for row in result if isinstance(row, dict)]
        if payload.get("status") == "0" and "No transactions found" in str(result):
            return []
        raise RuntimeError(f"BscScan API response error: {payload.get('message', result)}")

    async def normal_transactions(self, address: str, start_block: int = 0) -> list[dict]:
        return await self._request(
            module="account", action="txlist", address=address,
            startblock=str(start_block), endblock="99999999",
            page="1", offset="100", sort="asc",
        )

    async def token_transfers(self, address: str, start_block: int = 0) -> list[dict]:
        return await self._request(
            module="account", action="tokentx", address=address,
            startblock=str(start_block), endblock="99999999",
            page="1", offset="100", sort="asc",
        )
