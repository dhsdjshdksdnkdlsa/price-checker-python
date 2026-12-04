import asyncio
import json
import logging

from websockets.asyncio.client import connect

logger = logging.getLogger(__name__)


class BscWebSocketWakeup:
    def __init__(self, url: str, event: asyncio.Event) -> None:
        self.url = url
        self.event = event

    async def run(self) -> None:
        delay = 1
        while True:
            try:
                async with connect(
                    self.url,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=5,
                    max_size=2**20,
                ) as websocket:
                    await websocket.send(
                        json.dumps(
                            {
                                "jsonrpc": "2.0",
                                "id": 1,
                                "method": "eth_subscribe",
                                "params": ["newHeads"],
                            }
                        )
                    )
                    response = json.loads(await websocket.recv())
                    if response.get("error") or not response.get("result"):
                        raise RuntimeError(f"BSC WebSocket subscription failed: {response}")
                    subscription_id = response["result"]
                    logger.info("BSC WebSocket newHeads subscription connected")
                    delay = 1
                    async for raw in websocket:
                        try:
                            message = json.loads(raw)
                        except (TypeError, ValueError):
                            continue
                        params = message.get("params", {})
                        if (
                            message.get("method") == "eth_subscription"
                            and params.get("subscription") == subscription_id
                        ):
                            self.event.set()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("BSC WebSocket disconnected; reconnecting in %s seconds", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
