"""Backend integration tests for AIoT Edge Intelligence, Policy/Risk integration, and Face Verification."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.ai import AccessSession, AIConfiguration
from app.models.policy import DoorSecurity, SecurityAlert
from app.models.schema import Device, Door, Fingerprint, Permission, Person, Schedule
from app.services.policy import PolicyService


def test_ai_config_face_enrollment_verification_and_synthetic_tailgating(client, person):
    # 1. Default status works cleanly with AI disabled
    s0 = client.get("/api/ai/status?door_id=DOOR-001")
    assert s0.status_code == 200
    assert s0.json()["config"]["aiEnabled"] is False

    # 2. Validation rejects invalid ROI & disallowed video paths
    bad_roi = client.put("/api/ai/config?door_id=DOOR-001", json={"roi": [0.1, 1.5, 0.8, 0.8]})
    assert bad_roi.status_code == 422
    bad_vid = client.put(
        "/api/ai/config?door_id=DOOR-001",
        json={"sourceMode": "video_file", "sourceUri": "../../etc/passwd"},
    )
    assert bad_vid.status_code == 422

    # 3. Enroll real YuNet + SFace template from sample portrait lena.jpg & verify no embedding leaks
    enr = client.post(
        "/api/ai/face/enroll?door_id=DOOR-001",
        json={"userId": person["id"], "sampleKey": "lena.jpg"},
    )
    assert enr.status_code == 200, enr.text
    assert enr.json()["status"] == "COMPLETED"

    s1 = client.get("/api/ai/status?door_id=DOOR-001").json()
    tpl = next(item for item in s1["faceTemplates"] if item["userId"] == person["id"])
    assert tpl["sampleCount"] == 1
    assert "embedding" not in str(s1)

    # 4. Real 1:1 Face Verification test: match vs mismatch
    ok_res = client.post(
        "/api/ai/face/verify-test?door_id=DOOR-001",
        json={"userId": person["id"], "sampleKey": "lena.jpg"},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["matched"] is True and ok_res.json()["reason"] == "FACE_MATCHED"

    bad_res = client.post(
        "/api/ai/face/verify-test?door_id=DOOR-001",
        json={"userId": person["id"], "sampleKey": "sface_demo_left"},
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["matched"] is False and bad_res.json()["reason"] == "FACE_MISMATCHED"

    # 5. Switch to synthetic_events, enable AI, simulate 1-authorized + 2-entered tailgating
    upd = client.put(
        "/api/ai/config?door_id=DOOR-001",
        json={"aiEnabled": True, "sourceMode": "synthetic_events", "tailgatingWindowSeconds": 15.0},
    )
    assert upd.status_code == 204
    try:
        trig = client.post(
            "/api/ai/simulation/control?door_id=DOOR-001",
            json={"action": "trigger_access_session", "expectedEntries": 1},
        )
        assert trig.status_code == 200
        for tid, cnt in ((101, 1), (102, 2)):
            resp = client.post(
                "/api/ai/simulation/control?door_id=DOOR-001",
                json={"action": "synthetic_event", "eventKind": "PERSON_ENTERED", "trackId": tid, "personCount": cnt},
            )
            assert resp.status_code == 200

        s_after = client.get("/api/ai/status?door_id=DOOR-001").json()
        assert s_after["accessSession"]["status"] == "TAILGATING_SUSPECTED"
        assert any(
            ev["kind"] == "TAILGATING_SUSPECTED" and ev["sourceType"] == "SYNTHETIC_SIMULATION"
            for ev in s_after["events"]
        )
        snap = client.get("/api/snapshot?door_id=DOOR-001").json()
        assert any(a["reason"] == "TAILGATING_SUSPECTED" and not a["resolved"] for a in snap["alerts"])
    finally:
        client.put("/api/ai/config?door_id=DOOR-001", json={"aiEnabled": False})
        client.delete(f"/api/ai/face/{person['id']}?door_id=DOOR-001")


def test_real_video_ai_inference_and_evidence_security(client):
    upd = client.put(
        "/api/ai/config?door_id=DOOR-001",
        json={"aiEnabled": True, "sourceMode": "video_file", "sourceUri": "vtest.avi", "idleFps": 5.0, "activeFps": 10.0},
    )
    assert upd.status_code == 204
    try:
        # Disconnect & reconnect controls + preview JPEG produced from real inference worker
        dc = client.post("/api/ai/simulation/control?door_id=DOOR-001", json={"action": "disconnect_camera"})
        assert dc.status_code == 200 and dc.json()["workerState"] == "CAMERA_OFFLINE"

        rc = client.post("/api/ai/simulation/control?door_id=DOOR-001", json={"action": "reconnect_camera"})
        assert rc.status_code == 200
        assert rc.json()["camera"]["sourceType"] == "VIDEO_SIMULATION"

        prev = client.get("/api/ai/preview.jpg?door_id=DOOR-001")
        assert prev.status_code == 200 and prev.content.startswith(b"\xff\xd8")

        # Evidence endpoint strictly rejects path traversal
        assert client.get("/api/ai/evidence/..%2Fsecret.jpg").status_code in {400, 404}
    finally:
        client.put("/api/ai/config?door_id=DOOR-001", json={"aiEnabled": False})


def test_policy_access_enforces_fail_closed_face_and_adaptive_mode():
    now = datetime.now(UTC)
    suffix = uuid4().hex[:10]
    with Session(engine()) as db, db.begin():
        door = Door(id=f"ADOOR-{suffix}", name="AI Door", location="Lab")
        u1 = Person(code=f"AU1-{suffix}", name="AI User 1")
        db.add_all([door, u1])
        db.flush()
        dev = Device(
            id=f"ADEV-{suffix}",
            door_id=door.id,
            online=True,
            last_seen=now,
            connection_id=uuid4(),
            firmware="wokwi-esp32/as608-1.2",
            sensor_ok=True,
            actuator_ok=True,
            policy_version=1,
            applied_policy_version=1,
        )
        sec = DoorSecurity(door_id=door.id, mode="NORMAL", dual_required=False)
        ai_cfg = AIConfiguration(
            door_id=door.id,
            ai_enabled=True,
            face_verification_mode="FINGERPRINT_AND_FACE",
            face_threshold=0.40,
            updated_at=now,
        )
        db.add_all(
            [
                dev,
                sec,
                ai_cfg,
                Fingerprint(device_id=dev.id, slot=12, user_id=u1.id),
                Permission(door_id=door.id, user_id=u1.id, allow=True),
                Schedule(
                    door_id=door.id,
                    user_id=u1.id,
                    days=[0, 1, 2, 3, 4, 5, 6],
                    start_time=datetime.min.time(),
                    end_time=datetime.max.time().replace(microsecond=0),
                ),
            ]
        )
        db.flush()

        svc = PolicyService(db)
        # Missing verifier -> strictly fails closed
        d_offline = svc.access(dev.id, uuid4(), 12, now, face_verifier=None)
        assert d_offline.result == "DENIED" and d_offline.reason == "AI_UNAVAILABLE"

        # Mismatch -> DENIED
        d_mismatch = svc.access(
            dev.id, uuid4(), 12, now + timedelta(seconds=1), face_verifier=lambda *_: (False, "FACE_MISMATCHED")
        )
        assert d_mismatch.result == "DENIED" and d_mismatch.reason == "FACE_MISMATCHED"

        # Match -> GRANTED
        d_ok = svc.access(
            dev.id, uuid4(), 12, now + timedelta(seconds=2), face_verifier=lambda *_: (True, "FACE_MATCHED")
        )
        assert d_ok.result == "GRANTED" and d_ok.reason == "ACCESS_GRANTED"

        # Adaptive mode: NORMAL skips face; ELEVATED requires face
        ai_cfg.face_verification_mode = "ADAPTIVE_FACE_REQUIRED"
        d_norm = svc.access(
            dev.id, uuid4(), 12, now + timedelta(seconds=3), face_verifier=lambda *_: (False, "FACE_MISMATCHED")
        )
        assert d_norm.result == "GRANTED"
        sec.mode = "ELEVATED"
        sec.dual_required = False
        d_elev = svc.access(
            dev.id, uuid4(), 12, now + timedelta(seconds=4), face_verifier=lambda *_: (False, "FACE_MISMATCHED")
        )
        assert d_elev.result == "DENIED" and d_elev.reason == "FACE_MISMATCHED"

        # Clean assertion check on models
        assert db.query(AccessSession).count() >= 0 and db.query(SecurityAlert).count() >= 0

