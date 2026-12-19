import json
from secrets import randbelow

import pytest

from tcp_lock_sim.device import Simulator
from tcp_lock_sim.policy import DEFAULT_OPERATING


def pins():
    a = f"{randbelow(1000000):06d}"
    return a, f"{(int(a) + 1) % 1000000:06d}"


def test_no_web_clock_reboot_and_dual(tmp_path, monkeypatch):
    monkeypatch.delenv("TCP_LOCK_MQTT_DEVICE_PASSWORD", raising=False)
    db = tmp_path / "lock.sqlite"
    admin, pin = pins()
    sim = Simulator(db)
    sim.trusted_time = False
    sim.setup(admin, pin)
    sim.admin(admin)
    for slot in (1, 2):
        uid = sim.manage("SAVE_USER", {"name": f"U{slot}", "active": True})
        sim.manage("ENROLL", {"user": uid, "slot": slot})
    assert sim.authenticate("PIN", pin=pin)["result"] == "GRANTED"
    sim.manage("SECURITY", {"mode": "ELEVATED", "dual": False})
    assert sim.authenticate("PIN", pin=pin)["reason"] == "DUAL_FINGERPRINT_REQUIRED"
    assert sim.scan(1)["result"] == "PENDING"
    sim.close()
    sim = Simulator(db)
    try:
        sim.trusted_time = False
        sim.local.tick = lambda: 31 * 86400.0
        assert sim.scan(2)["result"] == "PENDING"
        assert sim.scan(2)["result"] == "PENDING"
        result = sim.scan(1)
        assert result["result"] == "GRANTED" and len(set(result["approvers"])) == 2 and result["at"] is None
        sim.admin(admin)
        sim.manage("DELETE_PRINT", {"slot": 2, "user": uid})
        assert sim.scan(2)["reason"] == "UNKNOWN_FINGERPRINT"
        assert sim.local.state["failures"]["FINGERPRINT"] == 0
        sim.manage("SECURITY", {"mode": "LOCKDOWN", "dual": False})
        assert sim.scan(1)["reason"] == "LOCKDOWN_ACTIVE"
        assert sim.authenticate("EXIT")["result"] == "GRANTED"
    finally:
        sim.close()


def test_separate_cooldowns_ring_and_pin_change(tmp_path, monkeypatch):
    monkeypatch.setattr("tcp_lock_sim.local.MAX_QUEUE", 8)
    db = tmp_path / "lock.sqlite"
    admin, pin = pins()
    sim = Simulator(db)
    sim.setup(admin, pin)
    sim.admin(admin)
    sim.manage("OPERATING", {"settings": {**DEFAULT_OPERATING, "failed_scan_lockout_threshold": None}})
    for _ in range(5):
        assert sim.authenticate("PIN", pin="bad")["reason"] == "INVALID_PIN"
    assert sim.scan(None)["reason"] == "DEVICE_LOCKOUT"
    assert sim.authenticate("REMOTE")["reason"] == "DEVICE_LOCKOUT"
    assert sim.authenticate("EXIT")["result"] == "GRANTED"
    for _ in range(5):
        with pytest.raises(ValueError):
            sim.admin(pin)
    sim.close()
    sim = Simulator(db)
    try:
        assert sim.authenticate("PIN", pin=pin)["reason"] == "DEVICE_LOCKOUT"
        with pytest.raises(ValueError, match="ADMIN_LOCKOUT"):
            sim.admin(admin)
        now = sim.local.tick()
        sim.local.tick = lambda: now + 16
        sim.admin(admin)
        other = f"{(int(pin) + 1) % 1000000:06d}"
        with pytest.raises(ValueError, match="PIN_CONFLICT"):
            sim.manage("PIN", {"pin_type": "UNLOCK", "pin": admin})
        sim.manage("PIN", {"pin_type": "UNLOCK", "pin": other})
        assert sim.authenticate("PIN", pin=pin)["reason"] == "INVALID_PIN"
        for _ in range(15):
            assert sim.authenticate("PIN", pin=other)["result"] == "GRANTED"
        assert sim.local.snapshot()["queued"] == 8 and sim.local.snapshot()["loss"] > 0
        public = json.dumps([sim.local.snapshot(), sim.local.batch()])
        assert all(k not in public for k in ('"pins"', '"salt"', '"hash"'))
    finally:
        sim.close()


def test_operating_windows_risk_and_revocation(tmp_path, monkeypatch):
    sim = Simulator(tmp_path / "lock.sqlite")
    admin, pin = pins()
    sim.setup(admin, pin)
    sim.admin(admin)
    uid = sim.manage("SAVE_USER", {"name": "A", "active": True})
    sim.manage("ENROLL", {"slot": 1, "user": uid})
    ticks = [sim.local.tick()]
    sim.local.tick = lambda: ticks[0]
    try:
        settings = {
            **DEFAULT_OPERATING,
            "failed_scan_lockout_threshold": 10,
            "failed_scan_cooldown_seconds": 30,
        }
        sim.manage("OPERATING", {"settings": settings})
        for _ in range(4):
            sim.scan(None)
        sim.manage("SAVE_USER", {"user": uid, "name": "A", "active": False})
        assert sim.scan(1)["reason"] == "USER_DISABLED"
        assert sim.local.state["failures"]["FINGERPRINT"] == 0
        ticks[0] += 61
        for _ in range(5):
            sim.scan(None)
        assert "MULTIPLE_FAILED_ATTEMPTS" in sim.local.state["alerts"] and not sim.local.cooldown()
        for _ in range(5):
            sim.scan(None)
        assert sim.local.cooldown() == 30 and sim.local.state["mode"] == "ELEVATED"
        assert any(
            e.get("evidence")
            for e in [json.loads(r[0]) for r in sim.store.db.execute("SELECT body FROM journal")]
        )
        ticks[0] += 31
        sim.admin(admin)
        sim.manage("SECURITY", {"mode": "NORMAL", "dual": False})
        sim.manage("SAVE_USER", {"user": uid, "name": "A", "active": True})
        assert sim.scan(1)["result"] == "GRANTED"
    finally:
        sim.close()


def test_corrupt_unlock_verifier_only_blocks_pin(tmp_path):
    db = tmp_path / "device.sqlite"
    admin, pin = pins()
    sim = Simulator(db)
    sim.setup(admin, pin)
    sim.admin(admin)
    uid = sim.manage("SAVE_USER", {"name": "A", "active": True})
    sim.manage("ENROLL", {"slot": 1, "user": uid})
    sim.local.state["pins"]["UNLOCK"] = ["bad", "bad"]
    with sim.store.db:
        sim.local.persist()
    sim.close()
    sim = Simulator(db)
    try:
        assert sim.authenticate("PIN", pin=pin)["reason"] == "LOCAL_DATA_ERROR"
        assert sim.scan(1)["result"] == "GRANTED"
    finally:
        sim.close()


def test_full_log_storage_error_preserves_valid_access(tmp_path):
    sim = Simulator(tmp_path / "lock.sqlite")
    admin, pin = pins()
    sim.setup(admin, pin)
    sim.admin(admin)
    user = sim.manage("SAVE_USER", {"name": "A", "active": True})
    sim.manage("ENROLL", {"user": user, "slot": 0})
    slot = sim.status()["fingerprints"][0]["slot"]
    sim.store.db.execute(
        "CREATE TRIGGER reject_log BEFORE INSERT ON journal BEGIN SELECT RAISE(FAIL,'full'); END"
    )
    try:
        assert sim.scan(slot)["result"] == "GRANTED"
        assert sim.authenticate("PIN", pin=pin)["result"] == "GRANTED"
        assert sim.local.snapshot()["loss"] >= 2
    finally:
        sim.close()


def test_failed_sensor_delete_revokes_before_reboot(tmp_path):
    path = tmp_path / "lock.sqlite"
    admin, pin = pins()
    sim = Simulator(path)
    sim.setup(admin, pin)
    sim.admin(admin)
    user = sim.manage("SAVE_USER", {"name": "A", "active": True})
    sim.manage("ENROLL", {"user": user, "slot": 1})
    sim.sensor_ok = False
    with pytest.raises(ValueError, match="DELETE_PRINT_FAILED"):
        sim.manage("DELETE_PRINT", {"user": user, "slot": 1})
    sim.close()
    sim = Simulator(path)
    try:
        assert sim.scan(1)["reason"] == "UNKNOWN_FINGERPRINT"
        assert sim.local.state["failures"]["FINGERPRINT"] == 0
    finally:
        sim.close()


def test_failed_core_write_rolls_back_memory_and_sensor_slot(tmp_path):
    sim = Simulator(tmp_path / "device.sqlite")
    admin, pin = pins()
    sim.setup(admin, pin)
    sim.admin(admin)
    user = sim.manage("SAVE_USER", {"name": "A", "active": True})
    revision = sim.status()["revision"]
    sim.store.db.execute(
        "CREATE TRIGGER reject_core BEFORE UPDATE ON local_state BEGIN SELECT RAISE(FAIL,'full'); END"
    )
    try:
        with pytest.raises(ValueError, match="LOCAL_DATA_ERROR"):
            sim.manage("ENROLL", {"user": user, "slot": 1})
        assert sim.status()["revision"] == revision
        assert sim.status()["fingerprints"] == []
        assert not sim.store.db.execute("SELECT 1 FROM sensor_slots WHERE slot=1").fetchone()
    finally:
        sim.close()


def test_relock_and_open_alarm_snapshot_configuration(tmp_path, monkeypatch):
    from time import sleep

    import tcp_lock_sim.device as module

    ticks = [100.0]
    monkeypatch.setattr(module, "monotonic", lambda: ticks[0])
    sim = Simulator(tmp_path / "device.sqlite")
    admin, pin = pins()
    sim.setup(admin, pin)
    sim.admin(admin)
    sim.thread.start()
    try:
        sim.authenticate("PIN", pin=pin)
        ticks[0] += 4.9
        sleep(0.08)
        assert sim.actuator == "UNLOCKED"
        sim.sensor("OPEN")
        sim.manage("OPERATING", {"settings": {**DEFAULT_OPERATING, "door_open_alarm_seconds": 600}})
        ticks[0] += 300
        sleep(0.08)
        assert "DOOR_LEFT_OPEN" in sim.status()["alerts"]
        assert sim.actuator == "UNLOCKED"
        sim.sensor("CLOSED")
        ticks[0] += 1.4
        sleep(0.08)
        assert sim.actuator == "UNLOCKED"
        ticks[0] += 0.2
        sleep(0.08)
        assert sim.actuator == "LOCKED"
        assert "DOOR_LEFT_OPEN" not in sim.status()["alerts"]
    finally:
        sim.close()


def test_security_audit_keeps_before_after_through_reboot(tmp_path):
    path = tmp_path / "security.sqlite"
    admin, pin = pins()
    sim = Simulator(path)
    try:
        sim.setup(admin, pin)
        sim.admin(admin)
        sim.manage("SECURITY", {"mode": "NORMAL", "dual": True})
        command = "c89a19d3-cd04-4dc3-8854-50dbe1c8f872"
        with sim.store.db:
            sim.local.change("SECURITY", {"mode": "LOCKDOWN", "dual": False}, web=True, command=command)
        revision = sim.status()["revision"]
    finally:
        sim.close()
    sim = Simulator(path)
    try:
        records = [json.loads(row[0]) for row in sim.store.db.execute("SELECT body FROM journal ORDER BY sequence")]
        local, web = [e for e in records if e["reason"] == "SECURITY"]
        assert local["method"] == "LOCAL_ADMIN"
        assert local["old"] == {"mode": "NORMAL", "dual": False}
        assert local["new"] == web["old"] == {"mode": "NORMAL", "dual": True}
        assert web["new"] == {"mode": "LOCKDOWN", "dual": False}
        assert web["method"] == "WEB_ADMIN" and web["command_id"] == command
        assert web["revision"] == revision == local["revision"] + 1
        assert sim.status()["mode"] == "LOCKDOWN" and not sim.status()["dual"]
        assert not any(key in web for key in ("pins", "pin", "salt", "verifier"))
    finally:
        sim.close()
