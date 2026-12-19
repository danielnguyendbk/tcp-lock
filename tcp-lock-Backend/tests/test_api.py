from datetime import UTC, datetime, timedelta
from uuid import uuid4

from conftest import WEB
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.auth import COOKIE, digest
from app.core.database import engine
from app.main import app
from app.models.schema import AdminSession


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
            client.post(
                "/api/doors/DOOR-001/commands/local",
                headers=WEB,
                json={
                    "requestId": str(uuid4()),
                    "expected_revision": 1,
                    "change": {"action": "REMOTE_UNLOCK"},
                },
            ).status_code
            == 401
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
