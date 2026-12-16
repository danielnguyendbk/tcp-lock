"""Loitering detection with session awareness, cooldown, and deduplication."""

from __future__ import annotations

from dataclasses import dataclass

from tcp_lock_ai.types import Track


@dataclass(frozen=True)
class LoiteringAlert:
    track_id: int
    dwell_seconds: float
    confidence: float
    occurred_at_s: float


class LoiteringDetector:
    """Flags confirmed tracks dwelling in door ROI beyond threshold without an active access session."""

    def __init__(self, *, threshold_seconds: float = 15.0, cooldown_seconds: float = 60.0):
        self.threshold_seconds = max(2.0, float(threshold_seconds))
        self.cooldown_seconds = max(5.0, float(cooldown_seconds))
        self._last_alert_by_track: dict[int, float] = {}
        self._last_global_alert_s: float = -1e9

    def reset(self) -> None:
        self._last_alert_by_track.clear()
        self._last_global_alert_s = -1e9

    def evaluate(
        self, tracks: list[Track], *, now_s: float, access_session_active: bool
    ) -> list[LoiteringAlert]:
        if access_session_active:
            return []
        alerts: list[LoiteringAlert] = []
        active_ids = {t.track_id for t in tracks}
        for tid in list(self._last_alert_by_track):
            if tid not in active_ids:
                del self._last_alert_by_track[tid]

        for track in tracks:
            if track.state != "CONFIRMED" or not track.in_roi:
                continue
            if track.dwell_seconds < self.threshold_seconds:
                continue
            last_track_alert = self._last_alert_by_track.get(track.track_id, -1e9)
            if now_s - last_track_alert < self.cooldown_seconds:
                continue
            if now_s - self._last_global_alert_s < min(self.cooldown_seconds, 15.0):
                continue
            self._last_alert_by_track[track.track_id] = now_s
            self._last_global_alert_s = now_s
            alerts.append(
                LoiteringAlert(
                    track_id=track.track_id,
                    dwell_seconds=round(track.dwell_seconds, 1),
                    confidence=track.bbox.confidence,
                    occurred_at_s=now_s,
                )
            )
        return alerts

