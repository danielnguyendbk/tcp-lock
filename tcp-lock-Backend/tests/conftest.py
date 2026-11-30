from os import environ
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command
from app.api.auth import passwords
from app.core.database import engine
from app.main import app
from app.models.schema import Admin

WEB = {"X-TCP-Lock-Request": "web"}


@pytest.fixture(scope="session", autouse=True)
def test_database():
    value = environ.get("TEST_DATABASE_URL", "")
    if not value:
        pytest.fail("Run the postgres-test Compose service and set TEST_DATABASE_URL")
    url = make_url(value)
    if url.host not in {"localhost", "127.0.0.1"} or url.database != "tcp_lock_test":
        pytest.fail("Integration tests require the dedicated loopback tcp_lock_test database")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", value)
        patch.setenv("APP_ENV", "test")
        command.upgrade(Config("alembic.ini"), "head")
        yield
        engine().dispose()
        engine.cache_clear()


@pytest.fixture
def credentials():
    username = "test-" + uuid4().hex
    password = token_urlsafe(24)
    with Session(engine()) as db:
        db.add(Admin(username=username, password_hash=passwords.hash(password)))
        db.commit()
    return {"username": username, "password": password}


@pytest.fixture
def client(credentials):
    with TestClient(app, headers=WEB) as test_client:
        assert test_client.post("/api/auth/login", json=credentials).status_code == 200
        yield test_client


@pytest.fixture
def person(client):
    response = client.post("/api/users", json={"name": "Người dùng test", "code": "TT-" + uuid4().hex[:12]})
    assert response.status_code == 201
    return response.json()
