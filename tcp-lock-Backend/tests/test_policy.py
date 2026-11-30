from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.engines.policy import TemporaryWindow, Window, identity_denial, remote_denial
from app.models.policy import DoorSecurity, DualSession, RiskEvent, SecurityAlert, TemporaryAccess
from app.models.schema import AccessLog, AuditLog, Device, Door, Fingerprint, Permission, Person, Schedule
from app.services.policy import EventConflict, PolicyService
from app.services.policy_worker import process_due

MONDAY = datetime(2026, 11, 30, 1, tzinfo=UTC)  # 08:00 ICT


@pytest.fixture
def entry():
    suffix = uuid4().hex[:12]
    door_id, device_id = "TEST-DOOR-" + suffix, "TEST-DEVICE-" + suffix
    users = [uuid4(), uuid4()]
    with Session(engine()) as db, db.begin():
        db.add(Door(id=door_id, name="Cửa test", location="Test"))
        db.add_all(
            Person(id=id_, code=f"POL-{suffix}-{index}", name=f"Approver {index}")
            for index, id_ in enumerate(users)
        )
        db.flush()
        db.add_all([Device(id=device_id, door_id=door_id), DoorSecurity(door_id=door_id)])
        db.add_all(Permission(user_id=id_, door_id=door_id, allow=True) for id_ in users)
        db.flush()
        db.add_all(
            Fingerprint(device_id=device_id, user_id=id_, slot=12 + index) for index, id_ in enumerate(users)
        )
        db.add(Fingerprint(device_id=device_id, user_id=users[0], slot=14))
        db.add_all(
            Schedule(user_id=id_, door_id=door_id, days=[1], start_time=time(8), end_time=time(18))
            for id_ in users
        )
    return door_id, device_id, users


def scan(entry, slot, when=MONDAY, request=None):
    with Session(engine()) as db, db.begin():
        return PolicyService(db).access(entry[1], request or uuid4(), slot, when)


def test_pure_schedule_boundaries_and_deny_precedence():
    windows = [Window([1], time(8), time(12)), Window([1], time(13), time(18))]
    assert not windows[0].matches(MONDAY - timedelta(microseconds=1))
    assert windows[0].matches(MONDAY)
    assert not windows[0].matches(MONDAY + timedelta(hours=4))
    assert windows[1].matches(MONDAY + timedelta(hours=5))
    assert not windows[0].matches(MONDAY + timedelta(days=1))
    grant = TemporaryWindow(MONDAY, MONDAY + timedelta(hours=1))
    args = dict(active=True, windows=[], temporary=[grant], mode="NORMAL", now=grant.end)
    assert identity_denial(permission=False, **args) == "NO_PERMISSION"
    assert identity_denial(permission=None, **args) is None
    assert (
        identity_denial(permission=None, **(args | {"now": grant.end + timedelta(microseconds=1)}))
        == "TEMP_ACCESS_EXPIRED"
    )
    assert identity_denial(permission=None, **(args | {"mode": "ELEVATED"})) == "NO_PERMISSION"
    assert identity_denial(permission=True, **(args | {"temporary": []})) == "OUTSIDE_SCHEDULE"


def test_valid_scan_outside_schedule_and_unknown_are_auditable(entry):
    granted = scan(entry, 12)
    assert (granted.result, granted.reason) == ("GRANTED", "ACCESS_GRANTED")
    assert scan(entry, 12, MONDAY + timedelta(hours=10)).reason == "OUTSIDE_SCHEDULE"
    assert scan(entry, None, MONDAY + timedelta(hours=10, seconds=1)).reason == "UNKNOWN_FINGERPRINT"
    with Session(engine()) as db:
        assert db.get(Device, entry[1]).actuator is None
        assert (
            db.scalar(select(func.count()).select_from(AccessLog).where(AccessLog.door_id == entry[0])) == 3
        )


def test_request_replay_expiry_collision_and_parallel_retry(entry):
    request = uuid4()
    with ThreadPoolExecutor(max_workers=2) as executor:
        first, retry = list(executor.map(lambda _: scan(entry, 12, request=request), range(2)))
    assert first.result == "GRANTED"
    assert first == retry
    assert scan(entry, 12, MONDAY + timedelta(seconds=2), request).reason == "REQUEST_EXPIRED"
    with pytest.raises(EventConflict):
        scan(entry, 13, request=request)
    with Session(engine()) as db:
        assert (
            db.scalar(select(func.count()).select_from(AccessLog).where(AccessLog.door_id == entry[0])) == 1
        )


def test_revoked_permission_blocks_retry_without_rewriting_original_log(entry, client):
    request = uuid4()
    assert scan(entry, 12, request=request).result == "GRANTED"
    door, _, users = entry
    assert client.put(f"/api/doors/{door}/permissions/{users[0]}", json={"allow": False}).status_code == 204
    assert scan(entry, 12, MONDAY + timedelta(seconds=1), request).reason == "NO_PERMISSION"
    with Session(engine()) as db:
        assert db.get(AccessLog, request).result == "GRANTED"
    with pytest.raises(ValueError):
        scan(entry, 12, MONDAY.replace(tzinfo=None))


def test_dual_needs_distinct_people_with_valid_policy(entry, client):
    door, _, users = entry
    assert client.put(f"/api/doors/{door}/security", json={"mode": "NORMAL", "dual": True}).status_code == 204
    first = scan(entry, 12)
    same = scan(entry, 14, MONDAY + timedelta(seconds=1))
    assert first.result == same.result == "PENDING"
    with Session(engine()) as db:
        assert db.get(DualSession, door).expires_at == MONDAY + timedelta(seconds=30)
    approved = scan(entry, 13, MONDAY + timedelta(seconds=29))
    assert approved.result == "GRANTED"
    assert (approved.first, approved.second) == tuple(users)
    log = client.get("/api/logs", params={"door_id": door, "result": "GRANTED"}).json()
    assert log[0]["approverIds"] == [str(id_) for id_ in users]


def test_dual_expires_and_revalidates_first_approver(entry, client):
    door, _, users = entry
    assert client.put(f"/api/doors/{door}/security", json={"mode": "NORMAL", "dual": True}).status_code == 204
    assert scan(entry, 12).result == "PENDING"
    with Session(engine()) as db, db.begin():
        PolicyService(db).check_deadlines(door, MONDAY + timedelta(seconds=30))
    assert scan(entry, 13, MONDAY + timedelta(seconds=30)).result == "PENDING"
    assert client.put(f"/api/doors/{door}/permissions/{users[1]}", json={"allow": False}).status_code == 204
    new_first = scan(entry, 12, MONDAY + timedelta(seconds=31))
    assert (new_first.result, new_first.first) == ("PENDING", users[0])
    reasons = [event["reason"] for event in client.get("/api/logs", params={"door_id": door}).json()]
    assert "DUAL_APPROVAL_TIMEOUT" in reasons and "DUAL_POLICY_CHANGED" in reasons


def test_temporary_api_requires_mapping_and_honors_revocation(entry, client, person):
    door, _, users = entry
    path = f"/api/doors/{door}/temporary-access"
    user = users[0]
    with Session(engine()) as db, db.begin():
        db.delete(db.get(Permission, (user, door)))
    window = {"start": MONDAY.isoformat(), "end": (MONDAY + timedelta(hours=1)).isoformat()}
    assert client.post(path, json={"userId": person["id"], **window}).status_code == 409
    assert (
        client.post(path, json={"userId": str(user), **window, "start": "2026-11-30T08:00"}).status_code
        == 422
    )
    granted = client.post(path, json={"userId": str(user), **window})
    assert granted.status_code == 201
    grant_id = granted.json()["id"]
    assert scan(entry, 12).result == "GRANTED"
    assert scan(entry, 12, MONDAY + timedelta(hours=1)).result == "GRANTED"
    assert scan(entry, 12, MONDAY + timedelta(hours=1, microseconds=1)).reason == "TEMP_ACCESS_EXPIRED"
    assert client.delete(f"/api/temporary-access/{grant_id}").status_code == 204
    assert scan(entry, 12, MONDAY + timedelta(hours=1, seconds=1)).reason == "NO_PERMISSION"
    snapshot = client.get("/api/snapshot", params={"door_id": door}).json()
    assert snapshot["temporary"][0]["revoked"] is True


def test_lockdown_and_remote_guards(entry, client):
    door, _, _ = entry
    grant_id = uuid4()
    assert scan(entry, 12, request=grant_id).result == "GRANTED"
    first_path = f"/api/doors/{door}/security"
    assert client.put(first_path, json={"mode": "LOCKDOWN", "dual": False}).status_code == 204
    assert scan(entry, 12, MONDAY + timedelta(seconds=1), grant_id).reason == "LOCKDOWN_ACTIVE"
    assert scan(entry, 12, MONDAY + timedelta(seconds=1)).reason == "LOCKDOWN_ACTIVE"
    with Session(engine()) as db, db.begin():
        service = PolicyService(db)
        assert service.remote_block(door, MONDAY) == "LOCKDOWN_ACTIVE"
        with pytest.raises(ValueError):
            service.set_security(service.lock(door), "NORMAL", False, MONDAY, None)
    assert remote_denial("NORMAL", True, False) == "SECOND_APPROVER_REQUIRED"
    assert remote_denial("NORMAL", False, True) == "DEVICE_LOCKOUT"
    assert client.put(first_path, json={"mode": "NORMAL", "dual": False}).status_code == 204
    assert scan(entry, 12, MONDAY + timedelta(seconds=3)).result == "GRANTED"


def test_failed_attempts_elevate_and_link_evidence(entry, client):
    door, _, _ = entry
    failures = [scan(entry, None, MONDAY + timedelta(seconds=second)) for second in range(3)]
    assert scan(entry, 12, MONDAY + timedelta(seconds=31)).reason == "DEVICE_LOCKOUT"
    assert scan(entry, 12, MONDAY + timedelta(seconds=32)).result == "PENDING"
    with Session(engine()) as db:
        assert db.get(DoorSecurity, door).mode == "ELEVATED"
        risk = db.scalar(select(RiskEvent).where(RiskEvent.door_id == door, RiskEvent.level == "HIGH"))
        assert risk.score == 6
        assert [item["eventId"] for item in risk.evidence] == [str(item.event_id) for item in failures]
        assert (
            db.scalar(
                select(AuditLog).where(AuditLog.action == "RISK_ELEVATED", AuditLog.target.startswith(door))
            ).admin_id
            is None
        )
    snapshot = client.get("/api/snapshot", params={"door_id": door}).json()
    alerts = {alert["reason"]: alert for alert in snapshot["alerts"]}
    assert {"MULTIPLE_FAILED_ATTEMPTS", "RISK_MEDIUM", "RISK_HIGH"} <= alerts.keys()
    assert client.post(f"/api/alerts/{alerts['RISK_HIGH']['id']}/resolve").status_code == 204
    updated = client.get("/api/snapshot", params={"door_id": door}).json()
    assert next(item for item in updated["alerts"] if item["reason"] == "RISK_HIGH")["resolved"]
    assert updated["risk"]["evidence"] == snapshot["risk"]["evidence"]


def test_risk_does_not_accumulate_old_events_and_grant_resets_failed_count(entry):
    door, _, _ = entry
    scan(entry, None)
    scan(entry, None, MONDAY + timedelta(seconds=1))
    assert scan(entry, 12, MONDAY + timedelta(seconds=2)).result == "GRANTED"
    assert scan(entry, None, MONDAY + timedelta(seconds=62)).reason == "UNKNOWN_FINGERPRINT"
    scan(entry, None, MONDAY + timedelta(seconds=63))
    with Session(engine()) as db:
        assert db.get(DoorSecurity, door).mode == "NORMAL"
        latest = db.scalar(
            select(RiskEvent).where(RiskEvent.door_id == door).order_by(RiskEvent.at.desc()).limit(1)
        )
        assert latest.score == 4
        assert (
            db.scalar(
                select(SecurityAlert).where(
                    SecurityAlert.door_id == door,
                    SecurityAlert.kind == "MULTIPLE_FAILED_ATTEMPTS",
                )
            )
            is None
        )


def test_door_alert_persisted_worker_resolves_and_ignores_old_state(entry, client):
    door, device, _ = entry
    now = datetime.now(UTC)
    opened = now - timedelta(seconds=21)
    opening = uuid4()
    with Session(engine()) as db, db.begin():
        PolicyService(db).observe_door(device, opening, "OPEN", opened, opened)
    process_due()
    snapshot = client.get("/api/snapshot", params={"door_id": door}).json()
    alert = next(item for item in snapshot["alerts"] if item["reason"] == "DOOR_LEFT_OPEN")
    assert not alert["resolved"] and alert["evidence"][0]["eventId"] == str(opening)
    assert client.post(f"/api/alerts/{alert['id']}/resolve").status_code == 409
    with Session(engine()) as db, db.begin():
        service = PolicyService(db)
        service.observe_door(device, uuid4(), "CLOSED", now, now)
        service.observe_door(device, uuid4(), "OPEN", now - timedelta(seconds=3), now)
        service.observe_door(device, opening, "OPEN", opened, now)
    process_due()
    snapshot = client.get("/api/snapshot", params={"door_id": door}).json()
    assert snapshot["door"]["position"] == "CLOSED" and snapshot["door"]["actuator"] is None
    matching = [item for item in snapshot["alerts"] if item["reason"] == "DOOR_LEFT_OPEN"]
    assert len(matching) == 1 and matching[0]["resolved"]


def test_short_open_never_alerts_and_elevated_blocks_temporary_access(entry, client):
    door, device, users = entry
    with Session(engine()) as db, db.begin():
        service = PolicyService(db)
        service.observe_door(device, uuid4(), "OPEN", MONDAY, MONDAY)
        service.observe_door(
            device, uuid4(), "CLOSED", MONDAY + timedelta(seconds=19), MONDAY + timedelta(seconds=19)
        )
        service.check_deadlines(door, MONDAY + timedelta(seconds=25))
        assert service.open_alert(door, "DOOR_LEFT_OPEN") is None
        db.delete(db.get(Permission, (users[0], door)))
        db.add(
            TemporaryAccess(
                door_id=door,
                user_id=users[0],
                start_at=MONDAY,
                end_at=MONDAY + timedelta(hours=1),
            )
        )
    assert (
        client.put(f"/api/doors/{door}/security", json={"mode": "ELEVATED", "dual": False}).status_code == 204
    )
    assert scan(entry, 12).reason == "NO_PERMISSION"
