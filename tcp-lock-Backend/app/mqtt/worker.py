import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


async def watch_bridge(bridge, stop: asyncio.Event):
    while not stop.is_set():
        try:
            await asyncio.to_thread(bridge.tick)
        except (SQLAlchemyError, LookupError):
            logger.exception("Unable to refresh MQTT liveness")
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5)
        except TimeoutError:
            pass
