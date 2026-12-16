"""End-to-end AI pipeline tests on real vtest.avi video and synthetic event simulator."""

from __future__ import annotations

from tcp_lock_ai.camera import SyntheticEventSource, SyntheticEventSpec, VideoFileCamera
from tcp_lock_ai.config import ASSETS_DIR, AIConfig
from tcp_lock_ai.pipeline import EdgeAIWorker


def test_real_video_event_driven_pipeline():
    events: list[dict] = []
    cfg = AIConfig(
        ai_enabled=True,
        person_detection_enabled=True,
        loitering_enabled=True,
        tailgating_enabled=True,
        idle_fps=2.0,
        active_fps=10.0,
    )
    cam = VideoFileCamera(ASSETS_DIR / "videos" / "vtest.avi", target_size=(640, 480), loop=False)
    worker = EdgeAIWorker(cfg, camera=cam, on_event=events.append)
    worker._ensure_models()
    cam.open()
    for _ in range(6):
        metrics = worker.step_once(force_infer=True)
    cam.close()
    assert metrics.source_type == "VIDEO_SIMULATION"
    status = worker.get_status()
    assert status["personCount"] >= 1
    assert worker.get_overlay_jpeg() is not None
    assert any(ev["kind"] == "PERSON_DETECTED" and ev["source_type"] == "VIDEO_SIMULATION" for ev in events)


def test_synthetic_simulation_tailgating_flow():
    events: list[dict] = []
    cfg = AIConfig(ai_enabled=True, tailgating_enabled=True)
    src = SyntheticEventSource()
    worker = EdgeAIWorker(cfg, camera=src, on_event=events.append)
    src.open()
    worker.activate_access_session("sess-syn-1", expected_entries=1, window_seconds=10.0)
    src.enqueue(SyntheticEventSpec(kind="PERSON_ENTERED", track_id=101, person_count=1))
    src.enqueue(SyntheticEventSpec(kind="PERSON_ENTERED", track_id=102, person_count=2))
    worker.step_once()
    assert any(
        ev["kind"] == "TAILGATING_SUSPECTED" and ev["source_type"] == "SYNTHETIC_SIMULATION" for ev in events
    )
    src.disconnect()
    worker.step_once()
    assert worker.get_status()["workerState"] == "CAMERA_OFFLINE"

