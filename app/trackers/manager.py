import logging

logger = logging.getLogger(__name__)


class TrackerManager:
    """Owns independent scanner lifecycles; scanners are registered as they are implemented."""

    def __init__(self) -> None:
        self._tasks = []

    async def start(self) -> None:
        logger.info("Tracker manager initialized; no production scanners enabled yet.")

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
