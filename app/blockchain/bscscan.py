import asyncio

import httpx


class BscScanClient:
    """BSC address-history client supporting Etherscan V2 and NodeReal BSCTrace."""

    ETHERSCAN_BASE = "https://api.etherscan.io/v2/api"
    NODEREAL_BASE = "https://bsc-mainnet.nodereal.io/v1/{api_key}"
    CHAIN_ID = "56"
    NODEREAL_BLOCK_WINDOW = 100_000
    NODEREAL_PAGE_SIZE = 1000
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

    def __init__(
        self,
        api_key: str,
        timeout: float = 20.0,
        bsctrace_api_key: str = "",
        history_lookback_blocks: int = 1_000_000,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.bsctrace_api_key = (bsctrace_api_key or "").strip()
        self.history_lookback_blocks = max(0, int(history_lookback_blocks))
        self.timeout = timeout
        self._nodereal_semaphore = asyncio.Semaphore(1)
        self._nodereal_last_request = 0.0
        self._nodereal_min_request_interval = 1.8

    @property
    def enabled(self) -> bool:
        return bool(self.bsctrace_api_key or self.api_key)

    @staticmethod
    def _error_text(payload: dict) -> str:
        return (
            f"status={payload.get('status')!r}, "
            f"message={payload.get('message')!r}, "
            f"result={payload.get('result')!r}"
        )

    @staticmethod
    def _as_int(value, default: int = 0) -> int:
        if value is None or value == "":
            return default
        if isinstance(value, int):
            return value
        text = str(value)
        return int(text, 16) if text.lower().startswith("0x") else int(text)

    @classmethod
    def _normalize_nodereal_transfer(cls, item: dict, category: str) -> dict:
        block_number = cls._as_int(item.get("blockNum"))
        raw_value = cls._as_int(item.get("value"))
        timestamp = cls._as_int(
            item.get("blockTimestamp", item.get("blockTimeStamp"))
        )
        status = "0" if str(item.get("receiptsStatus", "1")) == "0" else "1"
        row = {
            "hash": str(item.get("hash") or ""),
            "blockNumber": str(block_number),
            "timeStamp": str(timestamp),
            "from": str(item.get("from") or ""),
            "to": str(item.get("to") or ""),
            "value": str(raw_value),
            "gasPrice": str(item.get("gasPrice") or "0"),
            "gasUsed": str(item.get("gasUsed") or "0"),
            "isError": "0" if status == "1" else "1",
            "txreceipt_status": status,
        }
        if category == "20":
            contract = str(item.get("contractAddress") or "")
            asset = str(item.get("asset") or "UNKNOWN")
            decimals = cls._as_int(item.get("decimal"), 0)
            row.update(
                {
                    "contractAddress": contract,
                    "tokenName": asset,
                    "tokenSymbol": asset,
                    "tokenDecimal": str(decimals),
                    # NodeReal does not expose logIndex in every response. This
                    # stable event key keeps distinct transfers in one tx separate.
                    "logIndex": str(
                        item.get("logIndex")
                        or ":".join(
                            (
                                str(block_number),
                                contract.lower(),
                                row["from"].lower(),
                                row["to"].lower(),
                                row["value"],
                                asset,
                            )
                        )
                    ),
                }
            )
        return row

    async def _nodereal_call(self, client, method: str, params: list):
        endpoint = self.NODEREAL_BASE.format(api_key=self.bsctrace_api_key)
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params,
        }
        last_error = "unknown NodeReal API error"
        async with self._nodereal_semaphore:
            for attempt in range(3):
                elapsed = asyncio.get_running_loop().time() - self._nodereal_last_request
                wait = self._nodereal_min_request_interval - elapsed
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    response = await client.post(endpoint, json=request)
                    self._nodereal_last_request = asyncio.get_running_loop().time()
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise RuntimeError("NodeReal returned an unexpected response type")
                    if payload.get("error"):
                        raise RuntimeError(f"NodeReal {method} error: {payload['error']}")
                    if "result" not in payload:
                        raise RuntimeError(f"NodeReal {method} response has no result")
                    return payload["result"]
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    self._nodereal_last_request = asyncio.get_running_loop().time()
                    status = (
                        exc.response.status_code
                        if isinstance(exc, httpx.HTTPStatusError)
                        else None
                    )
                    last_error = f"{type(exc).__name__}: {exc}"
                    retryable = (
                        isinstance(exc, (httpx.TimeoutException, httpx.TransportError))
                        or status == 429
                        or (status is not None and status >= 500)
                    )
                    if not retryable or attempt == 2:
                        raise RuntimeError(
                            f"NodeReal {method} failed after {attempt + 1} attempt(s): {last_error}"
                        ) from exc
                    await asyncio.sleep(1 + attempt)
        raise RuntimeError(f"NodeReal {method} failed: {last_error}")

    async def _nodereal_category(
        self, client, address: str, category: str, start_block: int, end_block: int
    ) -> list[dict]:
        rows: list[dict] = []
        seen: set[tuple] = set()
        for direction in ("fromAddress", "toAddress"):
            page_key = None
            page_keys = set()
            while True:
                filters = {
                    "category": [category],
                    "fromBlock": hex(start_block),
                    "toBlock": hex(end_block),
                    "order": "asc",
                    "maxCount": hex(self.NODEREAL_PAGE_SIZE),
                    direction: address,
                }
                if page_key:
                    filters["pageKey"] = page_key
                result = await self._nodereal_call(
                    client, "nr_getAssetTransfers", [filters]
                )
                if not isinstance(result, dict):
                    raise RuntimeError("NodeReal transfer response is not an object")
                transfers = result.get("transfers") or []
                for item in transfers:
                    if not isinstance(item, dict):
                        continue
                    key = (
                        str(item.get("hash") or "").lower(),
                        str(item.get("contractAddress") or "").lower(),
                        str(item.get("from") or "").lower(),
                        str(item.get("to") or "").lower(),
                        str(item.get("value") or ""),
                        str(item.get("blockNum") or ""),
                        str(item.get("logIndex") or ""),
                    )
                    if key not in seen:
                        seen.add(key)
                        rows.append(self._normalize_nodereal_transfer(item, category))
                next_key = result.get("pageKey")
                if not next_key:
                    break
                next_key = str(next_key)
                if next_key in page_keys:
                    raise RuntimeError("NodeReal returned a repeated pagination key")
                page_keys.add(next_key)
                page_key = next_key
        return rows

    async def _nodereal_paged(
        self, address: str, start_block: int, category: str
    ) -> list[dict]:
        if not self.bsctrace_api_key:
            raise RuntimeError("BSCTRACE_API_KEY is missing")
        headers = {"Accept": "application/json", "User-Agent": "PriceCheckerBot/1.0"}
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout), headers=headers
        ) as client:
            latest_hex = await self._nodereal_call(client, "eth_blockNumber", [])
            latest = self._as_int(latest_hex)
            effective_start = max(0, int(start_block))
            if effective_start == 0 and self.history_lookback_blocks:
                effective_start = max(0, latest - self.history_lookback_blocks)
                # A new database starts with a bounded lookback to avoid indexing
                # the entire BSC chain before the live scanner can begin.
            if effective_start > latest:
                return []
            rows: list[dict] = []
            window_start = effective_start
            while window_start <= latest:
                window_end = min(
                    window_start + self.NODEREAL_BLOCK_WINDOW - 1, latest
                )
                rows.extend(
                    await self._nodereal_category(
                        client, address, category, window_start, window_end
                    )
                )
                window_start = window_end + 1
            rows.sort(
                key=lambda row: (
                    self._as_int(row.get("blockNumber")),
                    str(row.get("hash") or ""),
                    str(row.get("logIndex") or ""),
                )
            )
            return rows

    async def address_transfers(
        self, address: str, start_block: int = 0
    ) -> tuple[list[dict], list[dict]]:
        """Fetch native and BEP-20 activity for an address in one indexed API call per block window."""
        if not self.bsctrace_api_key:
            raise RuntimeError("BSCTRACE_API_KEY is missing")
        headers = {"Accept": "application/json", "User-Agent": "PriceCheckerBot/1.0"}
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout), headers=headers
        ) as client:
            latest = self._as_int(await self._nodereal_call(client, "eth_blockNumber", []))
            effective_start = max(0, int(start_block))
            if effective_start == 0 and self.history_lookback_blocks:
                effective_start = max(0, latest - self.history_lookback_blocks)
            if effective_start > latest:
                return [], []

            native_rows: list[dict] = []
            token_rows: list[dict] = []
            seen: set[tuple] = set()
            window_start = effective_start
            while window_start <= latest:
                window_end = min(window_start + 999, latest)
                page_key = None
                page_keys = set()
                while True:
                    filters = {
                        "category": ["external", "20"],
                        "address": address,
                        "fromBlock": hex(window_start),
                        "toBlock": hex(window_end),
                        "order": "asc",
                        "excludeZeroValue": False,
                        "maxCount": hex(self.NODEREAL_PAGE_SIZE),
                    }
                    if page_key:
                        filters["pageKey"] = page_key
                    result = await self._nodereal_call(
                        client, "nr_getTransactionByAddress", [filters]
                    )
                    if not isinstance(result, dict):
                        raise RuntimeError("NodeReal address-history response is not an object")
                    for item in result.get("transfers") or []:
                        if not isinstance(item, dict):
                            continue
                        category = str(item.get("category") or "")
                        if category not in {"external", "20"}:
                            continue
                        key = (
                            str(item.get("hash") or "").lower(),
                            category,
                            str(item.get("contractAddress") or "").lower(),
                            str(item.get("from") or "").lower(),
                            str(item.get("to") or "").lower(),
                            str(item.get("value") or ""),
                            str(item.get("blockNum") or ""),
                            str(item.get("logIndex") or ""),
                        )
                        if key in seen:
                            continue
                        seen.add(key)
                        row = self._normalize_nodereal_transfer(item, category)
                        (native_rows if category == "external" else token_rows).append(row)
                    next_key = result.get("pageKey")
                    if not next_key:
                        break
                    next_key = str(next_key)
                    if next_key in page_keys:
                        raise RuntimeError("NodeReal returned a repeated pagination key")
                    page_keys.add(next_key)
                    page_key = next_key
                window_start = window_end + 1

            def sort_key(row: dict) -> tuple[int, str, str]:
                return (
                    self._as_int(row.get("blockNumber")),
                    str(row.get("hash") or ""),
                    str(row.get("logIndex") or ""),
                )

            native_rows.sort(key=sort_key)
            token_rows.sort(key=sort_key)
            return native_rows, token_rows

    async def _request(self, **params) -> list[dict]:
        if not self.api_key:
            raise RuntimeError(
                "BSCSCAN_API_KEY is missing. Configure BSCTRACE_API_KEY (recommended) "
                "or a paid Etherscan API key with BNB Smart Chain access."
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
                    response = await client.get(self.ETHERSCAN_BASE, params=query)
                    response.raise_for_status()
                    payload = response.json()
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
                            f"Etherscan API request failed after {attempt + 1} attempt(s): {last_error}"
                        ) from exc
                    await asyncio.sleep(1 + attempt)
                    continue

                if not isinstance(payload, dict):
                    raise RuntimeError(
                        f"Etherscan returned an unexpected response type: {type(payload).__name__}"
                    )

                result = payload.get("result")
                if isinstance(result, list):
                    return [row for row in result if isinstance(row, dict)]

                result_text = str(result or "").strip()
                detail = f"{payload.get('message') or ''} {result_text}".lower()
                if any(marker in detail for marker in self.EMPTY_RESULTS):
                    return []

                last_error = self._error_text(payload)
                if any(marker in detail for marker in self.RETRYABLE_MARKERS):
                    if attempt < 2:
                        await asyncio.sleep(1 + attempt)
                        continue
                    raise RuntimeError(
                        f"Etherscan temporary API error after 3 attempts: {last_error}"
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
                        "Configure BSCTRACE_API_KEY for NodeReal BSCTrace, or use a paid "
                        f"Etherscan plan. API response: {last_error}"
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
                        f"API response: {last_error}"
                    )

                raise RuntimeError(f"Etherscan API response error: {last_error}")

        raise RuntimeError(f"Etherscan API request failed: {last_error}")

    async def _etherscan_paged(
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
        if self.bsctrace_api_key:
            return await self._nodereal_paged(address, start_block, "external")
        return await self._etherscan_paged("txlist", address, start_block)

    async def token_transfers(self, address: str, start_block: int = 0) -> list[dict]:
        if self.bsctrace_api_key:
            return await self._nodereal_paged(address, start_block, "20")
        return await self._etherscan_paged("tokentx", address, start_block)
