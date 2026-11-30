import hashlib
import hmac
from datetime import UTC, datetime, time, timedelta
from secrets import token_urlsafe
from time import monotonic
from uuid import uuid4

import pytest

from tcp_lock_sim.device import Simulator
from tcp_lock_sim.policy import ZONE, canonical, evaluate
from tcp_lock_sim.storage import MAX_QUEUE


@pytest.fixture
def device(tmp_path, monkeypatch):
    monkeypatch.setenv("TCP_LOCK_MQTT_DEVICE_PASSWORD", token_urlsafe(32))
    monkeypatch.setenv("TCP_LOCK_MQTT_POLICY_KEY", token_urlsafe(32))
    sim = Simulator(tmp_path / "sim.sqlite3")
    try:
        yield sim
    finally:
        sim.close()


def policy(device, *, version=1, issued=None):
    now = issued or datetime.now(UTC)
    result = {
        "device_id": device.device_id,
        "policy_version": version,
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(seconds=120)).isoformat(),
        "mode": "NORMAL",
        "dual": False,
        "offline_allowed": True,
        "cooldown_until": None,
        "entries": {
            "12": {
                "active": True,
                "user_id": str(uuid4()),
                "allow": True,
                "windows": [
                    {"days": list(range(7)), "start": time.min.isoformat(), "end": time.max.isoformat()}
                ],
                "temporary": [],
            },
        },
    }
    result["signature"] = hmac.new(device.policy_key, canonical(result), hashlib.sha256).hexdigest()
    return result


def test_valid_signed_cache_and_tamper_fail_closed(device):
    good = policy(device)
    device.receive_policy(good)
    device.scan(12)
    assert device.status()["lastScan"][2] == "ACCESS_GRANTED"
    assert device.status()["actuator"] == "UNLOCKED"
    good["entries"]["13"] = good["entries"]["12"]
    device.store.save_cache(good)
    device.actuator = "LOCKED"
    device.scan(13)
    assert device.status()["lastScan"][2] == "OFFLINE_POLICY_UNTRUSTED"
    assert device.status()["actuator"] == "LOCKED"


def test_expired_and_drifting_cache_deny_and_queue(device):
    old = policy(device, issued=datetime.now(UTC) - timedelta(seconds=121))
    device.store.save_cache(old)
    device.anchor = (datetime.now(UTC), monotonic())
    device.scan(12)
    assert device.status()["lastScan"][2] == "OFFLINE_POLICY_EXPIRED"
    device.store.save_cache(policy(device, version=2))
    device.anchor = (datetime.now(UTC) - timedelta(minutes=1), monotonic())
    device.scan(12)
    assert device.status()["lastScan"][2] == "CLOCK_UNTRUSTED"
    assert device.status()["queued"] == 2 and device.status()["actuator"] == "LOCKED"


def test_version_replay_does_not_reestablish_clock_trust(device):
    body = policy(device, version=5)
    device.receive_policy(body)
    device.anchor = None
    device.receive_policy(body)
    device.scan(12)
    assert device.status()["lastScan"][2] == "CLOCK_UNTRUSTED"
    device.receive_policy(policy(device, version=6))
    device.scan(12)
    assert device.status()["lastScan"][1] == "GRANTED"


def test_full_queue_rejects_new_grant(device):
    device.receive_policy(policy(device))
    for _ in range(MAX_QUEUE):
        assert device.store.enqueue({"event_id": str(uuid4())})
    device.scan(12)
    assert device.status()["lastScan"][2] == "QUEUE_FULL"
    assert device.status()["queued"] == MAX_QUEUE and device.status()["actuator"] == "LOCKED"


def test_expired_or_duplicate_remote_command_does_not_actuate(device):
    device.receive_policy(policy(device))
    device.subscribed = True
    body = {
        "command_id": str(uuid4()),
        "kind": "REMOTE_UNLOCK",
        "expires_at": (device.now() - timedelta(seconds=1)).isoformat(),
    }
    device.receive_command(body)
    assert device.status()["actuator"] == "LOCKED"
    body.update(command_id=str(uuid4()), expires_at=(device.now() + timedelta(seconds=2)).isoformat())
    device.receive_command(body)
    assert device.status()["actuator"] == "UNLOCKED"
    first = device.relock
    device.receive_command(body)
    assert device.relock == first


def test_schedule_and_deny_precedence_match_m3_edges(device):
    data = policy(device)
    row = data["entries"]["12"]
    now = datetime(2026, 11, 30, 8, tzinfo=ZONE)
    row["windows"] = [{"days": [1], "start": "08:00", "end": "09:00"}]
    assert evaluate(data, 12, now)[0] == "ACCESS_GRANTED"
    assert evaluate(data, 12, now + timedelta(hours=1))[0] == "OUTSIDE_SCHEDULE"
    row["temporary"] = [{"start": now.isoformat(), "end": (now + timedelta(hours=1)).isoformat()}]
    assert evaluate(data, 12, now + timedelta(hours=1))[0] == "ACCESS_GRANTED"
    row["allow"] = False
    assert evaluate(data, 12, now)[0] == "NO_PERMISSION"
    data["dual"] = True
    assert evaluate(data, 12, now)[0] == "OFFLINE_POLICY_BLOCKED"
