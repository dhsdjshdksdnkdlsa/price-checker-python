import asyncio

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
        last_error = "unknown API error"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(3):
                try:
                    response = await client.get(self.BASE, params=query)
                    if response.status_code == 429 or response.status_code >= 500:
                        response.raise_for_status()
                    response.raise_for_status()
                    payload = response.json()
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    retryable = (
                        isinstance(exc, (httpx.TimeoutException, httpx.TransportError))
                        or (
                            isinstance(exc, httpx.HTTPStatusError)
                            and (exc.response.status_code == 429 or exc.response.status_code >= 500)
                        )
                    )
                    if not retryable or attempt == 2:
                        raise RuntimeError(f"BscScan request failed after {attempt + 1} attempt(s): {last_error}") from exc
                    await asyncio.sleep(1 * (attempt + 1))
                    continue

                result = payload.get("result")
                if isinstance(result, list):
                    return [row for row in result if isinstance(row, dict)]
                if payload.get("status") == "0" and "no transactions found" in str(result).lower():
                    return []

                message = payload.get("message")
                last_error = (
                    f"status={payload.get('status')!r}, message={message!r}, "
                    f"result={result!r}"
                )
                detail = f"{message or ''} {result or ''}".lower()
                retryable = any(
                    marker in detail
                    for marker in (
                        "rate limit",
                        "max rate",
                        "temporarily unavailable",
                        "server busy",
                        "timeout",
                        "gateway",
                        "try again",
                    )
                )
                if not retryable or attempt == 2:
                    raise RuntimeError(f"BscScan API response error: {last_error}")
                await asyncio.sleep(1 * (attempt + 1))

        raise RuntimeError(f"BscScan API request failed: {last_error}")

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
