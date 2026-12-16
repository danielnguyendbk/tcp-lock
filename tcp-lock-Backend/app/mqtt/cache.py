from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.policy import DoorSecurity, TemporaryAccess
from app.models.schema import Device, Fingerprint, Permission, Person, PinCredential, Schedule
from app.mqtt.wire import envelope, signed
from app.services.policy import PolicyService

CACHE_TTL_SECONDS = 120


def make_policy(db: Session, device: Device, security: DoorSecurity, now: datetime, key: bytes) -> dict:
    assignments = db.execute(
        select(Fingerprint.slot, Person.id, Person.active)
        .join(Person)
        .where(
            Fingerprint.device_id == device.id,
        )
    )
    pin_assignments = db.execute(
        select(PinCredential.pin_digest, Person.id, Person.active)
        .join(Person)
        .where(
            PinCredential.door_id == device.door_id,
        )
    )
    permissions = {
        rule.user_id: rule.allow
        for rule in db.scalars(select(Permission).where(Permission.door_id == device.door_id))
    }
    schedules: dict = {}
    for window in db.scalars(select(Schedule).where(Schedule.door_id == device.door_id)):
        schedules.setdefault(window.user_id, []).append(
            {
                "days": window.days,
                "start": window.start_time.isoformat(),
                "end": window.end_time.isoformat(),
            }
        )
    temporary: dict = {}
    for grant in db.scalars(
        select(TemporaryAccess).where(
            TemporaryAccess.door_id == device.door_id,
            TemporaryAccess.revoked_at.is_(None),
            grant_relevant(now),
        )
    ):
        temporary.setdefault(grant.user_id, []).append(
            {
                "start": grant.start_at.isoformat(),
                "end": grant.end_at.isoformat(),
            }
        )
    device.policy_version += 1
    return signed(
        envelope(
            device.id,
            device.connection_id,
            policy_version=device.policy_version,
            issued_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=CACHE_TTL_SECONDS)).isoformat(),
            mode=security.mode,
            dual=security.dual_required,
            offline_allowed=security.mode == "NORMAL" and not security.dual_required,
            cooldown_until=security.cooldown_until.isoformat()
            if PolicyService.cooling_down(security, now)
            else None,
            entries={
                str(slot): {
                    "active": active,
                    "user_id": str(user_id),
                    "allow": permissions.get(user_id),
                    "windows": schedules.get(user_id, []),
                    "temporary": temporary.get(user_id, []),
                }
                for slot, user_id, active in assignments
            },
            pins={
                digest: {
                    "active": active,
                    "user_id": str(user_id),
                    "allow": permissions.get(user_id),
                    "windows": schedules.get(user_id, []),
                    "temporary": temporary.get(user_id, []),
                }
                for digest, user_id, active in pin_assignments
            },
        ),
        key,
    )


def grant_relevant(now: datetime):
    # Keep expired grants within the cache horizon so the device can retain the expiry reason.
    return TemporaryAccess.end_at >= now - timedelta(seconds=CACHE_TTL_SECONDS)
