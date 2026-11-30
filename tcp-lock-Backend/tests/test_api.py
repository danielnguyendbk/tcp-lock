from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from conftest import WEB
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import COOKIE, digest
from app.core.database import engine
from app.main import app
from app.models.schema import AccessLog, AdminSession, Fingerprint


def test_anonymous_and_csrf_are_denied():
    with TestClient(app) as client:
        response = client.get("/api/snapshot")
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"
        assert (
            client.post("/api/auth/login", json={"username": "admin", "password": "sample"}).status_code
            == 403
        )
        assert (
            client.post("/api/users", headers=WEB, json={"code": "TEST", "name": "Test"}).status_code == 401
        )


def test_login_uses_revocable_httponly_cookie(credentials):
    with TestClient(app, headers=WEB) as client:
        assert client.post("/api/auth/login", json={**credentials, "password": "wrong"}).status_code == 401
        response = client.post("/api/auth/login", json=credentials)
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
        assert response.headers["cache-control"] == "no-store"
        token = client.cookies.get(COOKIE)
        with Session(engine()) as db:
            assert db.get(AdminSession, token) is None
            assert db.get(AdminSession, digest(token)) is not None
        assert client.get("/api/auth/me").json() == {"username": credentials["username"]}
        assert client.post("/api/auth/logout").status_code == 204
        client.cookies.set(COOKIE, token, path="/api")
        assert client.get("/api/auth/me").status_code == 401


def test_expired_session_and_lockout(client, credentials):
    token = client.cookies.get(COOKIE)
    with Session(engine()) as db:
        session = db.get(AdminSession, digest(token))
        session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/auth/me").status_code == 401
    for _ in range(8):
        assert client.post("/api/auth/login", json={**credentials, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json=credentials).status_code == 429


def test_user_uniqueness_soft_disable_and_audit(client, person, credentials):
    dup = client.post("/api/users", json={"name": "Other", "code": person["code"].lower()})
    assert dup.status_code == 409
    path = "/api/users/" + person["id"]
    assert client.put(path, json={**person, "name": "Tên đã cập nhật"}).json()["name"] == "Tên đã cập nhật"
    assert client.delete(path).status_code == 204
    assert client.delete(path).status_code == 204
    entry = next(item for item in client.get("/api/users").json() if item["id"] == person["id"])
    assert entry["active"] is False
    audit = [item for item in client.get("/api/audit").json() if item["target"] == person["code"]]
    assert [item["action"] for item in audit] == ["USER_DISABLED", "USER_UPDATED", "USER_CREATED"]
    assert all(item["actor"] == credentials["username"] for item in audit)
    assert client.put("/api/audit/" + audit[0]["id"], json={"action": "overwritten"}).status_code == 404


def test_allow_deny_and_multiple_schedule_windows(client, person):
    target = "/api/doors/DOOR-001/permissions/" + person["id"]
    missing_door = target.replace("DOOR-001", "DOOR-MISSING")
    assert client.put(missing_door, json={"allow": True}).status_code == 404
    window = {"start": "08:00", "end": "12:00", "days": [1, 2, 5]}
    assert client.post(target + "/schedules", json=window).status_code == 409
    assert client.put(target, json={"allow": True}).status_code == 204
    assert client.post(target + "/schedules", json={**window, "end": "07:00"}).status_code == 422
    assert client.post(target + "/schedules", json={**window, "days": [1, 1]}).status_code == 422
    first = client.post(target + "/schedules", json=window)
    second = client.post(target + "/schedules", json={**window, "start": "13:00", "end": "18:00"})
    assert first.status_code == second.status_code == 201
    first_path = "/api/schedules/" + first.json()["id"]
    assert client.put(first_path, json={**window, "start": "09:00"}).json()["start"] == "09:00"
    snapshot = client.get("/api/snapshot").json()
    schedules = [rule for rule in snapshot["schedules"] if rule["userId"] == person["id"]]
    assert len(schedules) == 2
    assert client.put(target, json={"allow": False}).status_code == 204
    assert client.post(target + "/schedules", json=window).status_code == 409
    assert client.delete(first_path).status_code == 204
    assert client.delete(target).status_code == 204
    snapshot = client.get("/api/snapshot").json()
    assert not any(rule["userId"] == person["id"] for rule in snapshot["schedules"])
    assert not any(rule["userId"] == person["id"] for rule in snapshot["permissions"])


def test_read_only_logs_and_day_filter_in_ict(client, person):
    actor = "Log person " + uuid4().hex
    with Session(engine()) as db:
        for minute, result in [(59, "DENIED"), (60, "GRANTED"), (61, "DENIED")]:
            event_at = datetime(2026, 11, 29, 16, tzinfo=UTC) + timedelta(minutes=minute)
            db.add(
                AccessLog(
                    event_id=uuid4(),
                    user_id=UUID(person["id"]),
                    door_id="DOOR-001",
                    device_id="SIM-001",
                    actor=actor,
                    result=result,
                    reason="TEST_FIXTURE",
                    at=event_at,
                )
            )
        db.commit()
    params = {"actor": actor.upper(), "day": "2026-11-30", "door_id": "DOOR-001"}
    logs = client.get("/api/logs", params=params).json()
    assert [item["result"] for item in logs] == ["DENIED", "GRANTED"]
    assert client.get("/api/logs", params={**params, "result": "GRANTED"}).json() == [logs[1]]
    assert client.get("/api/logs", params={**params, "limit": 1, "offset": 1}).json() == [logs[1]]
    assert client.delete("/api/logs/" + logs[0]["id"]).status_code == 404
    assert client.delete("/api/users/" + person["id"]).status_code == 204
    assert client.get("/api/logs", params=params).json() == logs


def test_registry_has_unknown_device_state_and_fingerprint_mapping_is_device_scoped(client, person):
    snapshot = client.get("/api/snapshot").json()
    assert snapshot["door"] == {
        "id": "DOOR-001",
        "name": "Cửa chính",
        "location": "Tầng 1 · Phòng Lab",
        "deviceId": "SIM-001",
        "position": None,
        "actuator": None,
        "lastSeen": None,
        "online": False,
        "mode": "NORMAL",
        "dual": False,
        "cooldownUntil": None,
        "firmware": None,
        "policyVersion": None,
        "virtual": False,
        "sensorOk": None,
        "actuatorOk": None,
    }
    assert client.post("/api/doors/DOOR-001/unlock").status_code == 404
    assert client.post("/api/fingerprints", json={"slot": 12, "userId": person["id"]}).status_code == 404
    with Session(engine()) as db:
        assert db.scalar(select(Fingerprint).where(Fingerprint.user_id == UUID(person["id"]))) is None
