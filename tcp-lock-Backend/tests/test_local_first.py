import os
from secrets import randbelow
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session
from tcp_lock_sim.device import Simulator
from tcp_lock_sim.policy import DEFAULT_OPERATING

from app.core.database import engine
from app.main import create_app
from app.models.edge import EdgeEvent
from app.models.schema import Device, Door
from app.services.edge import Event


def until(read, seconds=8):
    end = monotonic() + seconds
    while monotonic() < end:
        value = read()
        if value:
            return value
        sleep(0.05)
    pytest.fail("Device/backend state did not converge")


@pytest.mark.parametrize("format", ["legacy", "operating", "security"])
def test_audit_formats_preserve_existing_data_and_reject_secret_fields(format):
    payload = dict(
        id=str(uuid4()), sequence=1, revision=4, kind="AUDIT", at=None,
        method="LOCAL_ADMIN", result="APPLIED", reason="SECURITY",
    )
    if format == "operating":
        payload.update(reason="OPERATING", old=dict(DEFAULT_OPERATING), new=dict(DEFAULT_OPERATING))
    elif format == "security":
        payload.update(old={"mode": "NORMAL", "dual": False}, new={"mode": "NORMAL", "dual": True})
    assert Event.model_validate(payload).model_dump(mode="json", exclude_none=True) == {
        **{k: v for k, v in payload.items() if v is not None}, "approvers": [], "evidence": [],
    }
    if format != "legacy":
        with pytest.raises(ValidationError):
            Event.model_validate({**payload, "new": {**payload["new"], "pin": "secret-not-allowed"}})


@pytest.mark.mqtt
def test_real_local_first_round_trip(credentials, tmp_path, monkeypatch):
    assert os.environ["TCP_LOCK_MQTT_DEVICE_ID"] == "SIM-TEST"
    monkeypatch.setenv("TCP_LOCK_MQTT_ENABLED", "1")
    monkeypatch.setenv("TCP_LOCK_HEARTBEAT_TTL", "2")
    door = "LOCAL-" + uuid4().hex[:12]
    with Session(engine()) as db, db.begin():
        db.execute(delete(EdgeEvent).where(EdgeEvent.device_id == "SIM-TEST"))
        db.add(Door(id=door, name=door, location="Test"))
        db.flush()
        device = db.get(Device, "SIM-TEST")
        if device:
            device.door_id = door
            device.edge_snapshot = None
        else:
            db.add(Device(id="SIM-TEST", door_id=door))
    sim = Simulator(tmp_path / "edge.sqlite", heartbeat=0.3)
    pin = f"{randbelow(1000000):06d}"
    admin = f"{(int(pin) + 1) % 1000000:06d}"
    sim.setup(admin, pin)
    sim.admin(admin)
    user = sim.manage("SAVE_USER", {"name": "Test Local", "active": True})
    sim.manage("ENROLL", {"slot": 8, "user": user})
    sim.manage("PAIR", {"enable": True})
    sim.trusted_time = False
    event = sim.scan(8)
    assert event["result"] == "GRANTED" and event["at"] is None
    sim.trusted_time = True
    with TestClient(
        create_app(), base_url="https://testserver", headers={"X-TCP-Lock-Request": "web"}
    ) as api:
        assert api.post("/api/auth/login", json=credentials).status_code == 200

        def snap():
            return api.get("/api/snapshot", params={"door_id": door}).json()

        url = f"/api/doors/{door}/commands/local"
        try:
            sim.start()
            until(lambda: snap().get("localFirst"))
            assert snap()["people"][0]["id"] == user
            until(lambda: any(e["id"] == event["id"] and e["at"] is None for e in snap()["events"]))

            def submit(change, password=None):
                if password is not None:
                    change = {**change, "password": password}
                return api.post(
                    url,
                    json={
                        "requestId": str(uuid4()),
                        "expected_revision": snap()["door"]["policyVersion"],
                        "change": change,
                    },
                )

            def confirmed(response, key="change", status="EXECUTED"):
                assert response.status_code == 202, response.status_code
                identifier = response.json()["id"]
                until(
                    lambda: (
                        (snap().get(key) or {}).get("id") == identifier and snap()[key]["status"] == status
                    )
                )

            confirmed(submit({"action": "REMOTE_UNLOCK"}), "command")
            assert sim.status()["actuator"] == "UNLOCKED"
            candidate = f"{(int(pin) + 2) % 1000000:06d}"
            change = {"action": "PIN", "pin_type": "UNLOCK", "pin": candidate, "current": ""}
            if os.environ.get("TCP_LOCK_MQTT_CA_FILE"):
                before = snap()
                rejected = submit(change, "incorrect-reauth-password")
                assert rejected.status_code == 403
                assert api.get("/api/auth/me").status_code == 200
                assert snap().get("change") == before.get("change")
                assert sim.local.state["revision"] == before["door"]["policyVersion"]
                assert sim.authenticate("PIN", pin=pin)["result"] == "GRANTED"
                confirmed(submit(change, credentials["password"]))
                assert sim.authenticate("PIN", pin=pin)["reason"] == "INVALID_PIN"
                assert sim.authenticate("PIN", pin=candidate)["result"] == "GRANTED"
                admin_change = {**change, "pin_type": "ADMIN", "pin": pin, "current": candidate}
                confirmed(submit(admin_change, credentials["password"]), status="FAILED")
                confirmed(submit({**admin_change, "current": admin}, credentials["password"]))
                admin = pin
                sim.admin(admin)
                public = str(snap()["audit"])
                assert candidate not in public and credentials["password"] not in public
            else:
                assert submit(change, credentials["password"]).status_code == 409
            revision = snap()["door"]["policyVersion"]
            cmd = {
                "requestId": str(uuid4()),
                "expected_revision": revision,
                "change": {"action": "SECURITY", "mode": "LOCKDOWN", "dual": False},
            }
            response = api.post(url, json=cmd)
            assert response.status_code == 202, response.text
            until(lambda: snap().get("change", {}).get("status") == "EXECUTED")
            assert snap()["door"]["mode"] == "LOCKDOWN"
            audit = until(lambda: next(
                (a["details"] for a in snap()["audit"]
                 if a["action"] == "SECURITY" and a["details"].get("command_id") == response.json()["id"]),
                None,
            ))
            assert audit["old"] == {"mode": "NORMAL", "dual": False}
            assert audit["new"] == {"mode": "LOCKDOWN", "dual": False}
            assert api.post(url, json=cmd).json()["id"] == response.json()["id"]
            assert (
                api.post(
                    url, json={**cmd, "change": {"action": "SECURITY", "mode": "NORMAL", "dual": False}}
                ).status_code
                == 409
            )
            assert api.post(url, json={**cmd, "requestId": str(uuid4())}).status_code == 409
            assert sim.scan(8)["reason"] == "LOCKDOWN_ACTIVE"
            sim.disconnect()
            until(lambda: not snap()["door"]["online"])
            assert (
                api.post(
                    url, json={**cmd, "requestId": str(uuid4()), "expected_revision": revision + 1}
                ).status_code
                == 409
            )
            sim.admin(admin)
            sim.manage("DELETE_PRINT", {"slot": 8, "user": user})
            sim.connect()
            until(lambda: snap()["door"]["online"] and not snap()["fingerprints"])
            events = api.get("/api/logs", params={"door_id": door}).json()
            assert [e["id"] for e in events].count(event["id"]) == 1
        finally:
            sim.close()


@pytest.mark.parametrize("corruption", ["older_revision", "same_revision_change", "event_reuse"])
def test_snapshot_conflict_rolls_back_and_keeps_unknown_time(tmp_path, corruption):
    from datetime import UTC, datetime

    from app.mqtt.bridge import Bridge, Settings
    from app.mqtt.wire import Heartbeat
    from app.services.edge import ingest

    sim = Simulator(tmp_path / "state.sqlite")
    admin, pin = "714236", "839145"
    sim.setup(admin, pin)
    sim.trusted_time = False
    event = sim.authenticate("PIN", pin=pin)
    device_id = "UNIT-" + uuid4().hex[:12]
    door = "DOOR-" + uuid4().hex[:12]
    connection = str(uuid4())

    def packet(state, journal):
        return Heartbeat.model_validate(
            {
                "schema_version": 1,
                "device_id": device_id,
                "connection_id": connection,
                "timestamp": datetime.now(UTC),
                "event_id": str(uuid4()),
                "firmware": "unit/local-first",
                "sensor_ok": True,
                "actuator_ok": True,
                "position": "CLOSED",
                "actuator": None,
                "edge": state,
                "journal": journal,
            }
        )

    try:
        with Session(engine()) as db, db.begin():
            db.add(Door(id=door, name="Test", location="Test"))
            db.flush()
            db.add(Device(id=device_id, door_id=door))
        with Session(engine()) as db, db.begin():
            device = db.get(Device, device_id)
            message = packet(sim.local.snapshot(), sim.local.batch())
            ids = ingest(db, device, message, datetime.now(UTC))
            assert event["id"] in ids
        state = sim.local.snapshot()
        journal = sim.local.batch()
        if corruption == "older_revision":
            state["revision"] -= 1
        elif corruption == "same_revision_change":
            state["mode"] = "LOCKDOWN"
        else:
            next(e for e in journal if e["id"] == event["id"])["reason"] = "INVALID_PIN"
        with pytest.raises(ValueError), Session(engine()) as db, db.begin():
            ingest(db, db.get(Device, device_id), packet(state, journal), datetime.now(UTC))
        with Session(engine()) as db:
            device = db.get(Device, device_id)
            assert device.edge_snapshot["mode"] == "NORMAL"
            row = db.get(EdgeEvent, (device_id, UUID(event["id"])))
            assert row.at is None
        bridge = Bridge(Settings("127.0.0.1", 18885, device_id, "x" * 32, b"x" * 32, None), lambda: None)
        assert bridge.process(object()) == (None, False)
    finally:
        sim.close()
