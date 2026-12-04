import asyncio
from typing import Any

import httpx


class HttpClient:
    def __init__(self, timeout: float = 12.0, max_attempts: int = 3) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            headers={"User-Agent": "PriceCheckerPython/0.1"},
        )
        self.max_attempts = max(1, max_attempts)

    async def _get(
        self, url: str, params: dict | None = None, headers: dict | None = None
    ) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(self.max_attempts):
            try:
                response = await self._client.get(url, params=params, headers=headers)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as exc:
                last_error = exc
                status = exc.response.status_code
                if status != 429 and status < 500:
                    raise
                retry_after = exc.response.headers.get("Retry-After")
                try:
                    delay = (
                        min(8.0, max(0.25, float(retry_after)))
                        if retry_after
                        else 0.5 * (2**attempt)
                    )
                except ValueError:
                    delay = 0.5 * (2**attempt)
            except httpx.RequestError as exc:
                last_error = exc
                delay = 0.5 * (2**attempt)
            if attempt + 1 < self.max_attempts:
                await asyncio.sleep(delay)
        if last_error is not None:
            raise last_error
        raise RuntimeError("HTTP request failed without an exception")

    async def get_json(
        self, url: str, *, params: dict | None = None, headers: dict | None = None
    ) -> Any:
        response = await self._get(url, params=params, headers=headers)
        return response.json()

    async def get_text(
        self, url: str, *, params: dict | None = None, headers: dict | None = None
    ) -> str:
        response = await self._get(url, params=params, headers=headers)
        return response.text

    async def close(self) -> None:
        await self._client.aclose()
