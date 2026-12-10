from datetime import UTC, datetime, time, timedelta
from json import loads
from os import environ
from queue import Queue
from threading import Event
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from conftest import WEB
from fastapi.testclient import TestClient
from paho.mqtt import client as mqtt
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect
from tcp_lock_sim.device import Simulator

from app.core.database import engine
from app.engines.policy import LOCAL_ZONE
from app.main import create_app
from app.models.mqtt import DeviceCommand
from app.models.policy import DoorSecurity, SecurityAlert
from app.models.schema import AuditLog, Device, Door, Fingerprint, Permission, Schedule
from app.mqtt.wire import PREFIX, canonical, signed

pytestmark = [
    pytest.mark.mqtt,
    pytest.mark.skipif(
        environ.get("TCP_LOCK_MQTT_DEVICE_ID") != "SIM-TEST" or environ.get("TCP_LOCK_MQTT_PORT") != "18885",
        reason="Requires the isolated M4 broker (SIM-TEST, port 18885)",
    ),
]

DOOR = "DOOR-MQTT-" + uuid4().hex[:12]
DEVICE = "SIM-TEST"


def wait_for(predicate, description, seconds=8):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        result = predicate()
        if result:
            return result
        sleep(0.07)
    pytest.fail("Timed out: " + description)


@pytest.fixture
def rig(tmp_path, credentials, monkeypatch):
    monkeypatch.setenv("TCP_LOCK_HEARTBEAT_TTL", "3")
    with Session(engine()) as db, db.begin():
        if not db.get(Door, DOOR):
            db.add(Door(id=DOOR, name="Cửa kiểm thử MQTT", location="Test"))
            db.flush()
            device = db.get(Device, DEVICE)
            if device is None:
                db.add(Device(id=DEVICE, door_id=DOOR))
            else:
                previous_door = device.door_id
                device.door_id = DOOR
                device.online, device.connection_id = False, None
                device.position, device.opened_at = None, None
                for alert in db.scalars(
                    select(SecurityAlert).where(
                        SecurityAlert.door_id == previous_door,
                        SecurityAlert.resolved_at.is_(None),
                    )
                ):
                    alert.resolved_at = datetime.now(UTC)
            db.add(DoorSecurity(door_id=DOOR))
        else:
            policy = db.get(DoorSecurity, DOOR)
            policy.mode, policy.dual_required, policy.cooldown_until = "NORMAL", False, None
            policy.failures_reset_at = datetime.now(UTC)
            device = db.get(Device, DEVICE)
            device.online, device.connection_id = False, None
            device.opened_at, device.position = None, None
            for alert in db.scalars(
                select(SecurityAlert).where(
                    SecurityAlert.door_id == DOOR,
                    SecurityAlert.resolved_at.is_(None),
                )
            ):
                alert.resolved_at = datetime.now(UTC)
    app = create_app()
    path = tmp_path / "mqtt.sqlite3"
    devices = []

    def new_simulator(drop_ack=False):
        sim = Simulator(path, heartbeat=0.7)
        sim.drop_sync_ack = drop_ack
        devices.append(sim)
        sim.start()
        return sim

    with TestClient(app, headers=WEB) as api:
        assert api.post("/api/auth/login", json=credentials).status_code == 200
        assert app.state.bridge.ready.wait(8)
        try:
            yield api, new_simulator, devices
        finally:
            for simulator in devices:
                simulator.close()


def snapshot(api):
    response = api.get("/api/snapshot", params={"door_id": DOOR})
    assert response.status_code == 200
    return response.json()


def logged(api, request_id):
    rows = api.get("/api/logs", params={"door_id": DOOR, "limit": 100}).json()
    return [row for row in rows if row["id"] == request_id]


def command(api, kind, request_id=None, **other):
    response = api.post(
        f"/api/doors/{DOOR}/commands/{kind}",
        json={
            "requestId": request_id or str(uuid4()),
            **other,
        },
    )
    assert response.status_code == 202, response.text
    return response.json()


def wait_command(api, kind, accepted, status, timeout=8):
    def check():
        current = snapshot(api)[kind]
        return (
            current if current and current["id"] == accepted["id"] and current["status"] == status else None
        )

    return wait_for(check, f"{kind} {status}", timeout)


def scan(sim, slot, expected):
    started = monotonic()
    id_ = sim.scan(slot)
    value = wait_for(
        lambda: result if (result := sim.status()["lastScan"]) and result[0] == id_ else None, "scan response"
    )
    assert value[2] == expected
    return id_, monotonic() - started


def security(api, mode="NORMAL", dual=False):
    assert api.put(f"/api/doors/{DOOR}/security", json={"mode": mode, "dual": dual}).status_code == 204


def schedule(user_id, *, days=None):
    user_id = UUID(str(user_id))
    days = days if days is not None else list(range(7))
    with Session(engine()) as db, db.begin():
        person = db.get(Permission, (user_id, DOOR))
        if not person:
            db.add(Permission(user_id=user_id, door_id=DOOR, allow=True))
            db.flush()
        window = db.scalar(select(Schedule).where(Schedule.user_id == user_id, Schedule.door_id == DOOR))
        if window:
            window.days = days
        else:
            db.add(Schedule(user_id=user_id, door_id=DOOR, days=days, start_time=time.min, end_time=time.max))


def enrollment_target(api):
    identity = {"name": "Enrollment integration", "code": "EN-" + uuid4().hex[:12]}
    response = api.post("/api/users", json=identity)
    assert response.status_code == 201
    with Session(engine()) as db:
        used = set(db.scalars(select(DeviceCommand.fingerprint_id).where(DeviceCommand.device_id == DEVICE)))
    return response.json()["id"], next(
        slot for slot in range(400, 2000) if used.isdisjoint(range(slot, slot + 5))
    ), identity


def test_enrollment_delayed_reconnect_and_replay(rig):
    api, create_simulator, _ = rig
    sim = create_simulator()
    wait_for(lambda: sim.status()["online"], "backend handshake")
    sim.enroll_delay = 6.0
    sim.drop_enrollment_result = True
    user, slot, _identity = enrollment_target(api)
    intent = str(uuid4())
    submitted = command(api, "enroll", request_id=intent, userId=user, fingerprintId=slot)
    progress = wait_command(api, "enrollment", submitted, "ACCEPTED")
    assert progress["expiresAt"] - submitted["expiresAt"] == 55_000
    assert command(api, "enroll", request_id=intent, userId=user, fingerprintId=slot)["id"] == submitted["id"]
    with sim.lock:
        heartbeat_before = sim.last_heartbeat
        origin = sim.connection_id
        sim.publish("command/ack", command_id=submitted["id"], status="EXECUTED")
    assert not any(item["slot"] == slot for item in snapshot(api)["fingerprints"])

    def evidence():
        with sim.lock:
            row = sim.store.enrollment()
            return row if row and row["status"] == "EXECUTED" else None

    row = wait_for(evidence, "sensor stored after six seconds")
    assert sim.last_heartbeat > heartbeat_before + 4
    assert snapshot(api)["enrollment"]["status"] == "ACCEPTED"
    assert not any(item["slot"] == slot for item in snapshot(api)["fingerprints"])
    with sim.lock:
        sim.publish("command/ack", connection_id=str(uuid4()),
                    **{key: row[key] for key in ("command_id", "status", "enrollment")})
    sleep(0.2)
    assert snapshot(api)["enrollment"]["status"] == "ACCEPTED"
    sim.close()
    replacement = create_simulator()
    wait_command(api, "enrollment", submitted, "EXECUTED")
    assert replacement.connection_id != origin
    with replacement.lock:
        replacement.publish("command/ack", **{key: row[key] for key in ("command_id", "status", "enrollment")})
    with Session(engine()) as db:
        assert db.get(Fingerprint, (DEVICE, slot)).user_id == UUID(user)
        assert len(list(db.scalars(select(AuditLog).where(
            AuditLog.action == "FINGERPRINT_ENROLLED", AuditLog.target == f"{DOOR}/{submitted['id']}"
        )))) == 1
    assert snapshot(api)["door"]["actuator"] == "LOCKED"


def test_enrollment_timeouts_occupied_and_disabled_user(rig, monkeypatch):
    monkeypatch.setenv("TCP_LOCK_ENROLLMENT_SECONDS", "10")
    api, create_simulator, _ = rig
    sim = create_simulator()
    wait_for(lambda: sim.status()["online"], "backend handshake")
    user, slot, identity = enrollment_target(api)
    sim.ignore_commands = True
    missed = command(api, "enroll", userId=user, fingerprintId=slot)
    assert wait_command(api, "enrollment", missed, "TIMEOUT")["reason"] == "ACK_TIMEOUT"
    retry = command(api, "enroll", userId=user, fingerprintId=slot)
    assert retry["reason"] == "SLOT_RECONCILIATION_REQUIRED"
    sim.ignore_commands = False
    with sim.lock:
        sim.store.db.execute("INSERT INTO sensor_slots VALUES (?)", (slot + 1,))
        sim.store.db.commit()
    occupied = command(api, "enroll", userId=user, fingerprintId=slot + 1)
    assert wait_command(api, "enrollment", occupied, "FAILED")["reason"] == "SLOT_OCCUPIED"
    wait_for(lambda: sim.store.enrollment() is None, "occupied slot result ACK")
    sim.enroll_delay = 15
    timed = command(api, "enroll", userId=user, fingerprintId=slot + 2)
    wait_command(api, "enrollment", timed, "ACCEPTED")
    assert wait_command(api, "enrollment", timed, "TIMEOUT", 12)["reason"] == "ENROLLMENT_TIMEOUT"
    wait_for(lambda: sim.store.enrollment() is None, "timeout result ACK")
    sim.enroll_delay = 2
    unavailable = command(api, "enroll", userId=user, fingerprintId=slot + 3)
    wait_command(api, "enrollment", unavailable, "ACCEPTED")
    sim.sensor_ok = False
    assert wait_command(api, "enrollment", unavailable, "FAILED")["reason"] == "SENSOR_UNAVAILABLE"
    wait_for(lambda: sim.store.enrollment() is None, "sensor result ACK")
    sim.sensor_ok = True
    with sim.lock:
        sim.report_heartbeat()
    wait_for(lambda: snapshot(api)["door"].get("sensorOk") is True, "sensor health restored")
    sim.drop_enrollment_result = True
    disabled = command(api, "enroll", userId=user, fingerprintId=slot + 4)
    wait_command(api, "enrollment", disabled, "ACCEPTED")
    assert api.delete(f"/api/users/{user}").status_code == 204
    assert api.put(f"/api/users/{user}", json={**identity, "active": True}).status_code == 200
    sim.drop_enrollment_result = False
    assert wait_command(api, "enrollment", disabled, "FAILED")["reason"] == "USER_DISABLED"
    assert not any(item["slot"] in range(slot, slot + 5) for item in snapshot(api)["fingerprints"])


def test_simulator_end_to_end(rig):
    api, create_simulator, devices = rig
    sim = create_simulator()

    def ready():
        door = snapshot(api)["door"]
        return (
            sim.status()["online"]
            and door["online"]
            and door["policyVersion"]
            and door["actuator"] == "LOCKED"
        )

    wait_for(ready, "heartbeat, policy ACK and initial lock projection")
    assert snapshot(api)["door"]["virtual"] is True

    with api.websocket_connect("/api/ws", headers={"origin": "http://testserver"}) as ws:
        assert ws.receive_json() == {"type": "invalidate"}
        issued = monotonic()
        sim.sensor("OPEN")
        assert ws.receive_json() == {"type": "invalidate"}
        wait_for(lambda: snapshot(api)["door"]["position"] == "OPEN", "MQTT sensor update")
        print(f"MQTT sensor to WS/API: {monotonic() - issued:.3f} s")
        assert snapshot(api)["door"]["actuator"] == "LOCKED"
        sim.sensor("CLOSED")
        wait_for(lambda: snapshot(api)["door"]["position"] == "CLOSED", "close update")

    slots = {item["slot"] for item in snapshot(api)["fingerprints"]}
    slot_a, slot_b = [slot for slot in range(100, 65536) if slot not in slots][:2]
    users = [
        api.post("/api/users", json={"name": f"MQTT test {label}", "code": "MQ-" + uuid4().hex[:12]}).json()[
            "id"
        ]
        for label in ("A", "B")
    ]
    sim.fail_enroll = True
    failed = command(api, "enroll", userId=users[0], fingerprintId=slot_a)
    assert wait_command(api, "enrollment", failed, "FAILED")["reason"] == "ENROLL_FAILED"
    assert not any(item["slot"] == slot_a for item in snapshot(api)["fingerprints"])
    sim.fail_enroll = False
    for user_id, slot in zip(users, [slot_a, slot_b], strict=True):
        accepted = command(api, "enroll", userId=user_id, fingerprintId=slot)
        wait_command(api, "enrollment", accepted, "EXECUTED")
        schedule(user_id)
    conflict = command(api, "enroll", userId=users[1], fingerprintId=slot_a)
    assert conflict["reason"] == "DUPLICATE_SLOT"

    id_, sample = scan(sim, slot_a, "ACCESS_GRANTED")
    assert logged(api, id_)[0]["result"] == "GRANTED"
    assert sim.status()["actuator"] == "UNLOCKED" and sim.status()["position"] == "CLOSED"
    print(f"MQTT scan to decision: {sample:.3f} s")
    wait_for(lambda: sim.status()["actuator"] == "LOCKED", "auto-lock after scan", seconds=7)

    today = (datetime.now(LOCAL_ZONE).weekday() + 1) % 7
    schedule(users[1], days=[(today + 1) % 7])
    scan(sim, slot_b, "OUTSIDE_SCHEDULE")
    scan(sim, None, "UNKNOWN_FINGERPRINT")
    schedule(users[1])

    security(api, dual=True)
    assert command(api, "unlock")["reason"] == "SECOND_APPROVER_REQUIRED"
    scan(sim, slot_a, "SECOND_APPROVER_REQUIRED")
    scan(sim, slot_a, "SECOND_APPROVER_REQUIRED")
    assert sim.status()["actuator"] == "LOCKED"
    dual, _ = scan(sim, slot_b, "ACCESS_GRANTED")
    assert logged(api, dual)[0]["approverIds"] == users
    security(api, "LOCKDOWN")
    scan(sim, slot_a, "LOCKDOWN_ACTIVE")
    assert command(api, "unlock")["reason"] == "LOCKDOWN_ACTIVE"
    security(api)

    user_id = UUID(users[1])
    with Session(engine()) as db, db.begin():
        db.delete(db.get(Permission, (user_id, DOOR)))
    now = datetime.now(UTC)
    grant = api.post(
        f"/api/doors/{DOOR}/temporary-access",
        json={
            "userId": users[1],
            "start": (now - timedelta(seconds=1)).isoformat(),
            "end": (now + timedelta(seconds=2)).isoformat(),
        },
    )
    assert grant.status_code == 201
    scan(sim, slot_b, "ACCESS_GRANTED")
    sleep(2.05)
    scan(sim, slot_b, "TEMP_ACCESS_EXPIRED")
    schedule(user_id)

    def fresh_normal():
        with sim.lock:
            body = sim.store.cache()
            return body and body["mode"] == "NORMAL" and not body["dual"] and sim.backend_live()

    wait_for(fresh_normal, "fresh NORMAL local cache")
    wait_for(lambda: snapshot(api)["door"]["actuator"] == "LOCKED", "locked before remote command", seconds=7)
    request_id = str(uuid4())
    remote = command(api, "unlock", request_id)
    wait_command(api, "command", remote, "EXECUTED")
    wait_for(lambda: snapshot(api)["door"]["actuator"] == "UNLOCKED", "remote actuator telemetry")
    assert command(api, "unlock", request_id)["id"] == remote["id"]
    assert any(
        item["action"] == "REMOTE_UNLOCK_BY_ADMIN" and remote["id"] in item["target"]
        for item in snapshot(api)["audit"]
    )
    wait_for(lambda: snapshot(api)["door"]["actuator"] == "LOCKED", "remote relock", seconds=7)

    sim.ignore_commands = True
    lost = command(api, "unlock")
    assert wait_command(api, "command", lost, "TIMEOUT", timeout=8)["reason"] == "ACK_TIMEOUT"
    assert snapshot(api)["door"]["actuator"] == "LOCKED"
    sim.ignore_commands = False

    sim.disconnect()
    wait_for(lambda: not snapshot(api)["door"]["online"], "stale heartbeat")
    assert command(api, "unlock")["reason"] == "DEVICE_OFFLINE"
    offline, _ = scan(sim, slot_a, "ACCESS_GRANTED")
    assert sim.status()["queued"] == 1 and not logged(api, offline)

    sim.close()
    devices.remove(sim)
    sim = create_simulator(drop_ack=True)
    wait_for(lambda: logged(api, offline), "offline event committed after simulator restart")
    sleep(1.2)
    assert sim.status()["queued"] == 1 and len(logged(api, offline)) == 1
    sim.drop_sync_ack = False
    wait_for(lambda: sim.status()["queued"] == 0, "persisted queue drained after backend ACK")
    assert logged(api, offline)[0]["source"] == "OFFLINE"
    wait_for(ready, "recovery heartbeat")
    scan(sim, slot_a, "ACCESS_GRANTED")
    sim.sensor("OPEN")
    wait_for(
        lambda: next(
            (a for a in snapshot(api)["alerts"] if a["reason"] == "DOOR_LEFT_OPEN" and not a["resolved"]),
            None,
        ),
        "held-open alert",
        seconds=24,
    )
    assert sim.status()["actuator"] == "LOCKED" and sim.status()["position"] == "OPEN"
    sim.sensor("CLOSED")
    wait_for(
        lambda: next(
            (a for a in snapshot(api)["alerts"] if a["reason"] == "DOOR_LEFT_OPEN" and a["resolved"]), None
        ),
        "resolved alert",
    )

    for _ in range(3):
        scan(sim, None, "UNKNOWN_FINGERPRINT")
    scan(sim, slot_a, "DEVICE_LOCKOUT")
    state = snapshot(api)
    assert state["door"]["mode"] == "ELEVATED" and sim.status()["buzzes"] >= 1
    assert {"MULTIPLE_FAILED_ATTEMPTS", "RISK_HIGH"} <= {
        item["reason"] for item in state["alerts"] if not item["resolved"]
    }
    assert state["risk"]["score"] >= 6 and state["risk"]["evidence"]
    assert state["door"]["actuator"] == "LOCKED"


def test_clock_challenge_before_heartbeat(rig):
    api, _, _ = rig
    ready = Event()
    responses = Queue()
    request = f"{PREFIX}/{DEVICE}/clock/request"
    response = f"{PREFIX}/{DEVICE}/clock/response"
    probe = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="clock-" + uuid4().hex[:12], protocol=mqtt.MQTTv5
    )
    probe.username_pw_set(DEVICE, environ["TCP_LOCK_MQTT_DEVICE_PASSWORD"])
    probe.on_connect = lambda client, _d, _f, reason, _p: (
        None if reason.is_failure else client.subscribe(response, qos=1)
    )
    probe.on_subscribe = lambda _c, _d, _m, reasons, _p: (
        ready.set() if reasons and all(not reason.is_failure for reason in reasons) else None
    )
    probe.on_message = lambda _c, _d, message: responses.put(message)

    probe.connect("127.0.0.1", 18885)
    probe.loop_start()
    try:
        assert ready.wait(5)
        initial_door = snapshot(api)["door"]
        packet = {
            "schema_version": 1,
            "device_id": DEVICE,
            "connection_id": str(uuid4()),
            "nonce": str(uuid4()),
        }
        sent_at = datetime.now(UTC)
        for challenge in ({"device_id": "OTHER"}, {"nonce": "invalid"}, {}):
            probe.publish(request, canonical({**packet, **challenge}), qos=1)

        message = responses.get(timeout=5)
        assert message.topic == response and message.qos == 1 and not message.retain
        assert 0 < message.properties.MessageExpiryInterval <= 2
        payload = loads(message.payload)
        timestamp = datetime.fromisoformat(payload["timestamp"])
        assert sent_at <= timestamp <= datetime.now(UTC)
        assert payload == signed(
            {**packet, "timestamp": payload["timestamp"]}, environ["TCP_LOCK_MQTT_POLICY_KEY"].encode()
        )
        assert snapshot(api)["door"] == initial_door
        assert initial_door["online"] is False
    finally:
        probe.disconnect()
        probe.loop_stop()


def test_acl_and_websocket_requires_session(rig):
    api, _, _ = rig
    with (
        pytest.raises(WebSocketDisconnect),
        api.websocket_connect("/api/ws", headers={"origin": "http://other.test"}),
    ):
        pass
    with TestClient(api.app, headers=WEB, raise_server_exceptions=True) as unauthenticated:
        # Bind the device test route to an existing registry; authentication runs before command dispatch.
        response = unauthenticated.post(
            f"/api/doors/{DOOR}/commands/unlock", json={"requestId": str(uuid4())}
        )
        assert response.status_code == 401
        with (
            pytest.raises(WebSocketDisconnect),
            unauthenticated.websocket_connect("/api/ws", headers={"origin": "http://testserver"}),
        ):
            pass
    refused = Event()
    anonymous = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="anonymous-" + uuid4().hex[:12], protocol=mqtt.MQTTv5
    )
    anonymous.on_connect = lambda _c, _d, _f, reason, _p: refused.set() if reason.is_failure else None
    anonymous.connect("127.0.0.1", 18885)
    anonymous.loop_start()
    try:
        assert refused.wait(5)
    finally:
        anonymous.disconnect()
        anonymous.loop_stop()

    ready = Event()
    puback = Event()
    results = []
    probe = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="acl-" + uuid4().hex[:12], protocol=mqtt.MQTTv5
    )
    probe.username_pw_set(DEVICE, environ["TCP_LOCK_MQTT_DEVICE_PASSWORD"])
    probe.on_connect = lambda _c, _d, _f, reason, _p: ready.set() if not reason.is_failure else None
    probe.on_publish = lambda _c, _d, _m, reason, _p: (results.append(reason.is_failure), puback.set())
    probe.connect("127.0.0.1", 18885)
    probe.loop_start()
    try:
        assert ready.wait(5)
        for topic in (
            f"{PREFIX}/OTHER/heartbeat",
            f"{PREFIX}/{DEVICE}/command",
            f"{PREFIX}/OTHER/clock/request",
            f"{PREFIX}/{DEVICE}/clock/response",
        ):
            puback.clear()
            probe.publish(topic, b"{}", qos=1)
            assert puback.wait(5)
            assert results[-1], f"Unexpected ACL allowance: {topic}"
    finally:
        probe.disconnect()
        probe.loop_stop()
