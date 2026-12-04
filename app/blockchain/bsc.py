import httpx


class BscRpc:
    def __init__(self, rpc_url: str, timeout: float = 15.0) -> None:
        self.rpc_url = rpc_url
        self.timeout = timeout
        self._request_id = 0

    async def call(self, method: str, params: list) -> object:
        if not self.rpc_url:
            raise RuntimeError("BSC_RPC_URL is not configured")
        self._request_id += 1
        payload = {"jsonrpc": "2.0", "id": self._request_id, "method": method, "params": params}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(self.rpc_url, json=payload)
            response.raise_for_status()
            data = response.json()
        if "error" in data:
            raise RuntimeError(f"BSC RPC error: {data['error']}")
        return data.get("result")

    async def get_latest_block(self) -> int:
        result = await self.call("eth_blockNumber", [])
        return int(result, 16)
