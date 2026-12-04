import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)


class TrackerManager:
    """Runs independent long-lived jobs without coupling their failure domains."""

    def __init__(self) -> None:
        self._factories: dict[str, Callable[[], Awaitable[None]]] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    def register(self, name: str, factory: Callable[[], Awaitable[None]]) -> None:
        if name in self._factories:
            raise ValueError(f"Background job already registered: {name}")
        self._factories[name] = factory

    async def _supervise(self, name: str, factory: Callable[[], Awaitable[None]]) -> None:
        while True:
            try:
                await factory()
                logger.warning("Background job %s returned; restarting in 5 seconds", name)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Background job %s crashed; restarting in 5 seconds", name)
            await asyncio.sleep(5)

    async def start(self) -> None:
        for name, factory in self._factories.items():
            if name not in self._tasks or self._tasks[name].done():
                self._tasks[name] = asyncio.create_task(
                    self._supervise(name, factory), name=f"tracker:{name}"
                )
        logger.info("Started %d background jobs", len(self._tasks))

    async def stop(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
