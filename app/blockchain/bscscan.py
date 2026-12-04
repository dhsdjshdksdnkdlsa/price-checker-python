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

    async def _paged(
        self,
        action: str,
        address: str,
        start_block: int,
        max_pages: int = 10,
        page_size: int = 1000,
    ) -> list[dict]:
        rows: list[dict] = []
        for page in range(1, max_pages + 1):
            batch = await self._request(
                module="account",
                action=action,
                address=address,
                startblock=str(start_block),
                endblock="99999999",
                page=str(page),
                offset=str(page_size),
                sort="asc",
            )
            rows.extend(batch)
            if len(batch) < page_size:
                break
        return rows

    async def normal_transactions(self, address: str, start_block: int = 0) -> list[dict]:
        return await self._paged("txlist", address, start_block)

    async def token_transfers(self, address: str, start_block: int = 0) -> list[dict]:
        return await self._paged("tokentx", address, start_block)
