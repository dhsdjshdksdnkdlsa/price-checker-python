import asyncio
import json

import httpx


class BscScanClient:
    # Etherscan API V2 is the supported API for BNB Smart Chain (chain ID 56).
    BASE = "https://api.etherscan.io/v2/api"
    CHAIN_ID = "56"
    RETRYABLE_MARKERS = (
        "rate limit",
        "max rate",
        "temporarily unavailable",
        "server busy",
        "timeout",
        "gateway",
        "try again",
        "busy",
        "too many requests",
    )
    EMPTY_RESULTS = (
        "no transactions found",
        "no records found",
        "no transactions",
        "no records",
    )

    def __init__(self, api_key: str, timeout: float = 20.0) -> None:
        self.api_key = (api_key or "").strip()
        self.timeout = timeout

    @staticmethod
    def _error_text(payload: dict) -> str:
        return (
            f"status={payload.get('status')!r}, "
            f"message={payload.get('message')!r}, "
            f"result={payload.get('result')!r}"
        )

    async def _request(self, **params) -> list[dict]:
        if not self.api_key:
            raise RuntimeError(
                "BSCSCAN_API_KEY is missing. Configure a valid Etherscan API key "
                "for the Etherscan V2 API in the hosting environment."
            )

        query = {
            "chainid": self.CHAIN_ID,
            "apikey": self.api_key,
            **params,
        }
        last_error = "unknown API error"

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            headers={"Accept": "application/json", "User-Agent": "PriceCheckerBot/1.0"},
        ) as client:
            for attempt in range(3):
                try:
                    response = await client.get(self.BASE, params=query)
                    response.raise_for_status()
                    try:
                        payload = response.json()
                    except (ValueError, json.JSONDecodeError) as exc:
                        excerpt = response.text[:300].replace("\n", " ")
                        raise RuntimeError(
                            f"BscScan returned invalid JSON (HTTP {response.status_code}): {excerpt!r}"
                        ) from exc
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    status_code = (
                        exc.response.status_code
                        if isinstance(exc, httpx.HTTPStatusError)
                        else None
                    )
                    last_error = f"{type(exc).__name__}: {exc}"
                    retryable = (
                        isinstance(exc, (httpx.TimeoutException, httpx.TransportError))
                        or status_code == 429
                        or (status_code is not None and status_code >= 500)
                    )
                    if not retryable or attempt == 2:
                        raise RuntimeError(
                            f"BscScan HTTP request failed after {attempt + 1} attempt(s): {last_error}"
                        ) from exc
                    await asyncio.sleep(1 + attempt)
                    continue

                if not isinstance(payload, dict):
                    raise RuntimeError(
                        f"BscScan returned an unexpected response type: {type(payload).__name__}"
                    )

                result = payload.get("result")
                if isinstance(result, list):
                    return [row for row in result if isinstance(row, dict)]

                result_text = str(result or "").strip()
                detail = f"{payload.get('message') or ''} {result_text}".lower()

                # The explorer reports an empty account history as status=0 / NOTOK.
                if any(marker in detail for marker in self.EMPTY_RESULTS):
                    return []

                last_error = self._error_text(payload)
                if any(marker in detail for marker in self.RETRYABLE_MARKERS):
                    if attempt < 2:
                        await asyncio.sleep(1 + attempt)
                        continue
                    raise RuntimeError(
                        f"BscScan temporary API error after 3 attempts: {last_error}"
                    )

                if any(
                    marker in detail
                    for marker in (
                        "free api access is not supported",
                        "upgrade your api plan",
                        "chain is not supported on your plan",
                        "not supported for this chain",
                    )
                ):
                    raise RuntimeError(
                        "Etherscan API key plan does not include BNB Smart Chain (chainid=56). "
                        "Upgrade to an API plan that supports BSC, or configure another "
                        f"supported BSC data provider. API response: {last_error}"
                    )

                if any(
                    marker in detail
                    for marker in (
                        "invalid api key",
                        "missing/invalid api key",
                        "api key",
                        "unauthorized",
                        "not authorized",
                    )
                ):
                    raise RuntimeError(
                        "Etherscan rejected the API key or its permissions. "
                        "Configure a valid Etherscan API key with BNB Smart Chain access. "
                        f"API response: {last_error}"
                    )

                raise RuntimeError(f"BscScan API response error: {last_error}")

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
