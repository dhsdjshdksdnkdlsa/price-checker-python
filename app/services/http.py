import httpx
from typing import Any


class HttpClient:
    def __init__(self, timeout: float = 12.0) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            headers={"User-Agent": "PriceCheckerPython/0.1"},
        )

    async def get_json(self, url: str, *, params: dict | None = None,
                       headers: dict | None = None) -> Any:
        response = await self._client.get(url, params=params, headers=headers)
        response.raise_for_status()
        return response.json()

    async def close(self) -> None:
        await self._client.aclose()
