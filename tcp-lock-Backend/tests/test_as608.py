from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.schema import Admin, Device, Door, Fingerprint, Person, RetiredFingerprint
from app.mqtt.bridge import Bridge, OfflineBatch
from app.mqtt.commands import CommandAck, prepare_command, receive_ack
from app.mqtt.wire import envelope


def test_as608_device_ack_controls_mapping_and_preserves_offline_history():
    now = datetime.now(UTC)
    session_id = uuid4()
    suffix = uuid4().hex[:12]
    with Session(engine()) as db, db.begin():
        admin = Admin(username=f"as608-{suffix}", password_hash="unused-test-hash")
        user = Person(code=f"AS-{suffix}", name="AS608 test")
        door = Door(id=f"AS-DOOR-{suffix}", name="AS608", location="Test")
        db.add_all([admin, user, door])
        db.flush()
        device = Device(
            id=f"AS-DEV-{suffix}", door_id=door.id, online=True, last_seen=now,
            connection_id=session_id, firmware="as608-esp32/1.2", sensor_ok=True,
            policy_version=4, applied_policy_version=4,
        )
        db.add(device)
        db.flush()

        def prepare(kind, at, user_id=None):
            return prepare_command(
                db, device, admin_id=admin.id, request_id=uuid4(), kind=kind,
                now=at, transport_ready=True, user_id=user_id, fingerprint_id=12,
            )

        def ack(command, at, status, session=session_id):
            return receive_ack(db, device, CommandAck.model_validate(envelope(
                device.id, session, command_id=str(command.id), status=status,
            )), at)

        key = (device.id, 12)
        enroll = prepare("ENROLL", now, user.id)
        assert enroll.expires_at - now == timedelta(seconds=60)
        assert ack(enroll, now, "ACCEPTED")
        assert db.get(Fingerprint, key) is None
        assert not ack(enroll, now, "EXECUTED", uuid4())
        assert ack(enroll, now + timedelta(seconds=7), "EXECUTED")
        assert db.get(Fingerprint, key).user_id == user.id

        now += timedelta(seconds=8)
        deletion = prepare("DELETE_FINGERPRINT", now)
        assert deletion.expires_at - now == timedelta(seconds=10)
        assert ack(deletion, now, "FAILED")
        assert db.get(Fingerprint, key) is not None
        deletion = prepare("DELETE_FINGERPRINT", now)
        assert ack(deletion, now, "EXECUTED")
        db.flush()
        assert db.get(Fingerprint, key) is None
        assert db.scalar(select(RetiredFingerprint.user_id).where(
            RetiredFingerprint.device_id == device.id,
        )) == user.id

        def event(at):
            return OfflineBatch.model_validate(envelope(device.id, session_id, events=[{
                "event_id": str(uuid4()), "occurred_at": at, "policy_version": 4,
                "user_id": str(user.id), "fingerprint_id": 12, "result": "GRANTED", "reason": "ACCESS_GRANTED",
            }]))

        assert Bridge.persist_offline(
            db, device, event(now - timedelta(seconds=1)), now, timedelta(seconds=60),
        )[0]
        with pytest.raises(ValueError, match="device-scoped"):
            Bridge.persist_offline(
                db, device, event(now + timedelta(milliseconds=10)), now, timedelta(seconds=60),
            )
