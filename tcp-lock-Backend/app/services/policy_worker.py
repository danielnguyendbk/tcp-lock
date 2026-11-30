import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import exists, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.engines.policy import PolicyRules
from app.models.policy import DualSession, SecurityAlert
from app.models.schema import Device, Door
from app.services.policy import PolicyService

logger = logging.getLogger(__name__)


def process_due() -> bool:
    now = datetime.now(UTC)
    rules = PolicyRules()
    with Session(engine()) as db:
        doors = set(db.scalars(select(DualSession.door_id).where(DualSession.expires_at <= now)))
        doors.update(
            db.scalars(
                select(Device.door_id)
                .join(Door)
                .where(
                    Door.active.is_(True),
                    Device.active.is_(True),
                    Device.opened_at <= now - rules.door_open_timeout,
                    ~exists().where(
                        SecurityAlert.door_id == Device.door_id,
                        SecurityAlert.kind == "DOOR_LEFT_OPEN",
                        SecurityAlert.resolved_at.is_(None),
                    ),
                )
            )
        )
    for door_id in doors:
        with Session(engine()) as db, db.begin():
            PolicyService(db, rules).check_deadlines(door_id, now)
    return bool(doors)


async def watch_policy(stop: asyncio.Event, notify) -> None:
    while not stop.is_set():
        try:
            if await asyncio.to_thread(process_due):
                notify()
        except (SQLAlchemyError, LookupError):
            logger.exception("Unable to process due access policy events")
        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
        except TimeoutError:
            pass
