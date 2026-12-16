"""Session-bound Tailgating Detection aligned with virtual line crossings."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from tcp_lock_ai.tracking.tracker import CrossingEvent

SessionStatus = Literal["ACTIVE", "COMPLETED", "TAILGATING_SUSPECTED", "INCONCLUSIVE", "CLOSED"]


@dataclass
class TrackedAccessSession:
    session_id: str
    expected_entries: int
    started_at_s: float
    expires_at_s: float
    actual_entries: int = 0
    actual_exits: int = 0
    status: SessionStatus = "ACTIVE"
    entered_track_ids: set[int] = field(default_factory=set)
    tailgating_reported: bool = False
    low_confidence_events: int = 0


class TailgatingMonitor:
    """Evaluates virtual line crossings strictly within active authorized access sessions."""

    def __init__(self, *, min_track_confidence: float = 0.45):
        self.min_track_confidence = min_track_confidence
        self.session: TrackedAccessSession | None = None

    def start_session(
        self, session_id: str, *, expected_entries: int, now_s: float, window_seconds: float = 12.0
    ) -> TrackedAccessSession:
        self.session = TrackedAccessSession(
            session_id=session_id,
            expected_entries=max(1, int(expected_entries)),
            started_at_s=now_s,
            expires_at_s=now_s + max(2.0, float(window_seconds)),
        )
        return self.session

    def mark_camera_offline(self) -> TrackedAccessSession | None:
        if self.session is not None and self.session.status == "ACTIVE":
            self.session.status = "INCONCLUSIVE"
        return self.session

    def update(
        self, crossings: list[CrossingEvent], *, now_s: float, door_closed: bool = False
    ) -> tuple[TrackedAccessSession | None, bool]:
        """Returns (session_snapshot, tailgating_triggered_now)."""
        if self.session is None:
            return None, False
        sess = self.session
        triggered_now = False

        if sess.status in {"ACTIVE", "TAILGATING_SUSPECTED"}:
            for ev in crossings:
                if ev.kind == "PERSON_ENTERED":
                    # Same track crossing back and forth in one session counts at most once
                    if ev.track_id not in sess.entered_track_ids:
                        sess.entered_track_ids.add(ev.track_id)
                        sess.actual_entries += 1
                    if ev.confidence < self.min_track_confidence:
                        sess.low_confidence_events += 1
                elif ev.kind == "PERSON_EXITED":
                    sess.actual_exits += 1

            if sess.actual_entries > sess.expected_entries:
                if sess.low_confidence_events > 0 and sess.status == "ACTIVE":
                    sess.status = "INCONCLUSIVE"
                else:
                    sess.status = "TAILGATING_SUSPECTED"
                    if not sess.tailgating_reported:
                        sess.tailgating_reported = True
                        triggered_now = True

            if (
                sess.status == "ACTIVE"
                and (
                    now_s >= sess.expires_at_s
                    or (door_closed and now_s >= sess.started_at_s + 1.5 and sess.actual_entries >= 1)
                )
            ):
                sess.status = "COMPLETED"
        return sess, triggered_now

    def close_session(self) -> TrackedAccessSession | None:
        if self.session is not None and self.session.status == "ACTIVE":
            self.session.status = "COMPLETED"
        return self.session
