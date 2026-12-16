"""Tracking, line crossing, Loitering, and Tailgating unit tests covering edge scenarios."""

from __future__ import annotations

from tcp_lock_ai.tracking import ByteStyleTracker, LoiteringDetector, TailgatingMonitor
from tcp_lock_ai.types import Detection


def _det(cx: float, cy: float, conf: float = 0.85) -> Detection:
    return Detection(x1=cx - 20, y1=cy - 40, x2=cx + 20, y2=cy + 40, confidence=conf)


def test_loitering_dwell_cooldown_and_session_exemption():
    tracker = ByteStyleTracker(confirm_hits=2, roi=(0.1, 0.1, 0.9, 0.9))
    loit = LoiteringDetector(threshold_seconds=5.0, cooldown_seconds=20.0)
    t = 0.0
    # Person stands near center inside ROI for 5 seconds without active session
    triggered_alerts = []
    for step in range(6):
        tracks, _ = tracker.update([_det(320, 200)], frame_width=640, frame_height=480, now_s=t + step)
        alerts = loit.evaluate(tracks, now_s=t + step, access_session_active=False)
        if step < 5:
            assert alerts == []
        triggered_alerts.extend(alerts)
    assert len(triggered_alerts) == 1 and triggered_alerts[0].dwell_seconds >= 5.0
    # Cooldown prevents duplicate alerts on subsequent frames
    tracks, _ = tracker.update([_det(320, 200)], frame_width=640, frame_height=480, now_s=7.0)
    assert loit.evaluate(tracks, now_s=7.0, access_session_active=False) == []
    # Active access session suppresses loitering alerts cleanly
    loit.reset()
    assert loit.evaluate(tracks, now_s=8.0, access_session_active=True) == []


def test_tailgating_single_double_exit_turnback_and_inconclusive():
    tracker = ByteStyleTracker(
        confirm_hits=1,
        roi=(0.05, 0.05, 0.95, 0.95),
        virtual_line=((0.05, 0.55), (0.95, 0.55)),
        entry_sign=1,
        line_hysteresis=0.02,
    )
    tg = TailgatingMonitor(min_track_confidence=0.45)

    # Case 1: 1 authorized, 1 entered cleanly; plus person turning back (re-cross same track) shouldn't double count
    tg.start_session("s1", expected_entries=1, now_s=0.0, window_seconds=10.0)
    path_y = [150, 220, 310, 220, 320]  # y=150 (0.31) -> crosses 264 (0.55) -> exits -> re-enters
    for idx, y in enumerate(path_y):
        _, cross = tracker.update([_det(200, y)], frame_width=640, frame_height=480, now_s=idx * 0.5)
        sess, triggered = tg.update(cross, now_s=idx * 0.5)
        assert not triggered
    assert sess is not None and sess.actual_entries == 1 and sess.status == "ACTIVE"

    # Case 2: 1 authorized, 2 distinct people enter consecutively -> TAILGATING_SUSPECTED
    tracker.reset()
    tg.start_session("s2", expected_entries=1, now_s=10.0, window_seconds=10.0)
    for step, (y1, y2) in enumerate([(150, 140), (230, 190), (315, 250), (350, 320)]):
        _, cross = tracker.update([_det(180, y1), _det(420, y2)], frame_width=640, frame_height=480, now_s=10.0 + step * 0.5)
        sess, triggered = tg.update(cross, now_s=10.0 + step * 0.5)
    assert sess is not None and sess.actual_entries == 2 and sess.status == "TAILGATING_SUSPECTED"

    # Case 3: Person exits only -> no entry count, no false alarm
    tracker.reset()
    tg.start_session("s3", expected_entries=1, now_s=20.0, window_seconds=5.0)
    for step, y in enumerate([340, 260, 180]):
        _, cross = tracker.update([_det(250, y)], frame_width=640, frame_height=480, now_s=20.0 + step * 0.5)
        sess, triggered = tg.update(cross, now_s=20.0 + step * 0.5)
        assert not triggered
    assert sess is not None and sess.actual_entries == 0 and sess.actual_exits == 1 and sess.status == "ACTIVE"

    # Case 4: Camera disconnects mid-session -> INCONCLUSIVE
    tg.mark_camera_offline()
    assert tg.session is not None and tg.session.status == "INCONCLUSIVE"
