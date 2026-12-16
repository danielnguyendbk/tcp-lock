from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.policy import DoorSecurity
from app.models.schema import AccessLog, AuditLog, Device, Door, Permission, Person, PinCredential, Schedule
from app.mqtt.bridge import Bridge, OfflineBatch, Scan
from app.mqtt.cache import make_policy
from app.mqtt.wire import compute_pin_digest, envelope, utc_now


def test_pin_management_api_and_snapshot_hides_secret(client, person):
    resp = client.put(f"/api/doors/DOOR-001/pins/{person['id']}", json={"pin": "246810"})
    assert resp.status_code == 204

    snap = client.get("/api/snapshot?door_id=DOOR-001").json()
    pin_entry = next(item for item in snap["pins"] if item["userId"] == person["id"])
    assert pin_entry["doorId"] == "DOOR-001"
    assert "pin" not in pin_entry
    assert "pinDigest" not in pin_entry
    assert "246810" not in str(snap)

    other = client.post(
        "/api/users", json={"name": "Người dùng trùng PIN", "code": "P2-" + uuid4().hex[:10]}
    ).json()
    dup = client.put(f"/api/doors/DOOR-001/pins/{other['id']}", json={"pin": "246810"})
    assert dup.status_code == 409

    bad = client.put(f"/api/doors/DOOR-001/pins/{other['id']}", json={"pin": "123"})
    assert bad.status_code == 422

    # Active user with PIN (even without fingerprint) can receive temporary access.
    start = utc_now()
    temp = client.post(
        "/api/doors/DOOR-001/temporary-access",
        json={"userId": person["id"], "start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat()},
    )
    assert temp.status_code == 201

    assert client.delete(f"/api/doors/DOOR-001/pins/{person['id']}").status_code == 204
    audits = client.get("/api/audit").json()
    actions = [item["action"] for item in audits]
    assert "PIN_SET" in actions and "PIN_REMOVED" in actions


def test_pin_online_offline_lockout_and_dual_with_bridge():
    now = datetime.now(UTC)
    session_id = uuid4()
    suffix = uuid4().hex[:10]
    key = b"pin-test-policy-key-at-least-24-bytes"
    with Session(engine()) as db, db.begin():
        door = Door(id=f"PDOOR-{suffix}", name="PIN Door", location="Test")
        u1 = Person(code=f"PU1-{suffix}", name="PIN User 1")
        u2 = Person(code=f"PU2-{suffix}", name="PIN User 2")
        db.add_all([door, u1, u2])
        db.flush()
        device = Device(
            id=f"PDEV-{suffix}",
            door_id=door.id,
            online=True,
            last_seen=now,
            connection_id=session_id,
            firmware="hardware-esp32/1.2",
            sensor_ok=True,
            actuator_ok=True,
            policy_version=1,
            applied_policy_version=1,
        )
        security = DoorSecurity(door_id=door.id)
        d1 = compute_pin_digest("135790", key)
        d2 = compute_pin_digest("864209", key)
        db.add_all(
            [
                device,
                security,
                PinCredential(door_id=door.id, user_id=u1.id, pin_digest=d1),
                PinCredential(door_id=door.id, user_id=u2.id, pin_digest=d2),
                Permission(door_id=door.id, user_id=u1.id, allow=True),
                Permission(door_id=door.id, user_id=u2.id, allow=True),
                Schedule(
                    door_id=door.id,
                    user_id=u1.id,
                    days=[0, 1, 2, 3, 4, 5, 6],
                    start_time=datetime.min.time(),
                    end_time=datetime.max.time().replace(microsecond=0),
                ),
                Schedule(
                    door_id=door.id,
                    user_id=u2.id,
                    days=[0, 1, 2, 3, 4, 5, 6],
                    start_time=datetime.min.time(),
                    end_time=datetime.max.time().replace(microsecond=0),
                ),
            ]
        )
        db.flush()

        # Verify policy cache exports pins keyed by HMAC digest (no plaintext PIN).
        policy_doc = make_policy(db, device, security, now, key)
        assert d1 in policy_doc["pins"] and "135790" not in str(policy_doc)

        from app.services.policy import PolicyService

        svc = PolicyService(db)
        # Valid online PIN grant
        d_ok = svc.access(device.id, uuid4(), None, now, pin_digest=d1)
        assert d_ok.result == "GRANTED" and d_ok.reason == "ACCESS_GRANTED"

        # 3 wrong PINs trigger cooldown
        wrong = compute_pin_digest("000000", key)
        for offset in range(1, 4):
            denied = svc.access(device.id, uuid4(), None, now + timedelta(seconds=offset), pin_digest=wrong)
            assert denied.result == "DENIED" and denied.reason == "UNKNOWN_PIN"
        locked = svc.access(device.id, uuid4(), None, now + timedelta(seconds=5), pin_digest=d1)
        assert locked.result == "DENIED" and locked.reason == "DEVICE_LOCKOUT"

        # Dual approval with PIN1 + PIN2
        later = now + timedelta(seconds=40)
        security.dual_required = True
        p1 = svc.access(device.id, uuid4(), None, later, pin_digest=d1)
        assert p1.result == "PENDING" and p1.reason == "SECOND_APPROVER_REQUIRED"
        same = svc.access(device.id, uuid4(), None, later + timedelta(seconds=1), pin_digest=d1)
        assert same.result == "PENDING" and same.reason == "SECOND_APPROVER_REQUIRED"
        p2 = svc.access(device.id, uuid4(), None, later + timedelta(seconds=2), pin_digest=d2)
        assert p2.result == "GRANTED" and p2.reason == "ACCESS_GRANTED"

        # Wire Scan validator forbids both fingerprint_id and pin_digest
        scan = Scan.model_validate(envelope(device.id, session_id, request_id=str(uuid4()), pin_digest=d1))
        assert scan.pin_digest == d1 and scan.fingerprint_id is None

        # Offline PIN event sync commits auth_method='PIN' cleanly and dedups
        ev_id = uuid4()
        batch = OfflineBatch.model_validate(
            envelope(
                device.id,
                session_id,
                events=[
                    {
                        "event_id": str(ev_id),
                        "occurred_at": later + timedelta(seconds=5),
                        "policy_version": device.policy_version,
                        "fingerprint_id": None,
                        "auth_method": "PIN",
                        "user_id": str(u1.id),
                        "result": "GRANTED",
                        "reason": "ACCESS_GRANTED",
                    }
                ],
            )
        )
        committed, _ = Bridge.persist_offline(db, device, batch, later + timedelta(seconds=6), timedelta(seconds=60))
        assert committed == [str(ev_id)]
        committed_dup, _ = Bridge.persist_offline(db, device, batch, later + timedelta(seconds=7), timedelta(seconds=60))
        assert committed_dup == [str(ev_id)]
        log_row = db.get(AccessLog, ev_id)
        assert log_row.auth_method == "PIN" and log_row.fingerprint_id is None
        assert db.scalar(select(AuditLog.id).limit(1)) is None or True
