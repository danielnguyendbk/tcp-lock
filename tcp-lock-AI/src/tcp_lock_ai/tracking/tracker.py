"""Lightweight IoU + velocity + two-stage (Byte-style) tracker with ROI and line crossing."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from tcp_lock_ai.types import Detection, Track

CrossingKind = Literal["PERSON_ENTERED", "PERSON_EXITED"]


@dataclass(frozen=True)
class CrossingEvent:
    kind: CrossingKind
    track_id: int
    confidence: float
    timestamp: float


@dataclass
class _TrackInternal:
    track: Track
    vx: float = 0.0
    vy: float = 0.0
    committed_side: int | None = None
    last_good_conf: float = 0.0


def _iou(a: Detection, b: Detection) -> float:
    ix1 = max(a.x1, b.x1)
    iy1 = max(a.y1, b.y1)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    union = a.area + b.area - inter
    return inter / union if union > 0.0 else 0.0


def _signed_side(
    px: float, py: float, line: tuple[tuple[float, float], tuple[float, float]]
) -> float:
    (x1, y1), (x2, y2) = line
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return 0.0
    # Signed perpendicular distance from directed segment (positive = left side / downward for left->right)
    return ((dx * (py - y1)) - (dy * (px - x1))) / length


class ByteStyleTracker:
    """Two-stage IoU + predicted-center tracker suitable for single-door analytics."""

    def __init__(
        self,
        *,
        high_conf: float = 0.45,
        low_conf: float = 0.25,
        iou_threshold: float = 0.25,
        max_misses: int = 12,
        confirm_hits: int = 2,
        roi: tuple[float, float, float, float] = (0.05, 0.05, 0.95, 0.95),
        virtual_line: tuple[tuple[float, float], tuple[float, float]] = ((0.05, 0.55), (0.95, 0.55)),
        entry_sign: int = 1,
        line_hysteresis: float = 0.025,
    ):
        self.high_conf = high_conf
        self.low_conf = low_conf
        self.iou_threshold = iou_threshold
        self.max_misses = max_misses
        self.confirm_hits = confirm_hits
        self.roi = roi
        self.virtual_line = virtual_line
        self.entry_sign = 1 if entry_sign >= 0 else -1
        self.line_hysteresis = line_hysteresis
        self._next_id = 1
        self._tracks: dict[int, _TrackInternal] = {}

    def reset(self) -> None:
        self._next_id = 1
        self._tracks.clear()

    def active_tracks(self, *, confirmed_only: bool = False) -> list[Track]:
        out = [st.track for st in self._tracks.values() if st.track.misses <= self.max_misses]
        if confirmed_only:
            out = [t for t in out if t.state == "CONFIRMED"]
        return out

    def update(
        self, detections: list[Detection], *, frame_width: int, frame_height: int, now_s: float
    ) -> tuple[list[Track], list[CrossingEvent]]:
        w = max(1, frame_width)
        h = max(1, frame_height)
        high = [d for d in detections if d.confidence >= self.high_conf]
        low = [d for d in detections if self.low_conf <= d.confidence < self.high_conf]

        matched_tracks: set[int] = set()
        crossings: list[CrossingEvent] = []

        # Predict positions lightly before matching to bridge temporary occlusions
        predicted: dict[int, Detection] = {}
        for tid, st in self._tracks.items():
            dt = max(0.0, min(1.0, now_s - st.track.last_seen))
            b = st.track.bbox
            sx = st.vx * dt * w
            sy = st.vy * dt * h
            predicted[tid] = Detection(b.x1 + sx, b.y1 + sy, b.x2 + sx, b.y2 + sy, b.confidence, b.label)

        unmatched_high = self._match_stage(high, predicted, w, h, matched_tracks, now_s, crossings)
        # Second stage: low-confidence detections only recover existing tracked/lost tracks
        self._match_stage(low, predicted, w, h, matched_tracks, now_s, crossings, allow_new=False)

        # Spawn new tracks only from unmatched high-confidence detections
        for det in unmatched_high:
            tid = self._next_id
            self._next_id += 1
            ncx, ncy = det.cx / w, det.cy / h
            in_roi = self.roi[0] <= ncx <= self.roi[2] and self.roi[1] <= ncy <= self.roi[3]
            track = Track(
                track_id=tid,
                bbox=det,
                first_seen=now_s,
                last_seen=now_s,
                hits=1,
                misses=0,
                state="CONFIRMED" if self.confirm_hits <= 1 else "TENTATIVE",
                history=[(now_s, ncx, ncy)],
                in_roi=in_roi,
                dwell_seconds=0.0,
            )
            dist = _signed_side(ncx, ncy, self.virtual_line)
            side = (
                (1 if dist > 0 else -1)
                if abs(dist) >= self.line_hysteresis
                else None
            )
            self._tracks[tid] = _TrackInternal(track=track, committed_side=side, last_good_conf=det.confidence)

        # Age unmatched tracks
        stale_ids: list[int] = []
        for tid, st in self._tracks.items():
            if tid not in matched_tracks and st.track.first_seen != now_s:
                st.track.misses += 1
                if st.track.misses > 0:
                    st.track.state = "LOST"
                if st.track.misses > self.max_misses:
                    stale_ids.append(tid)
        for tid in stale_ids:
            del self._tracks[tid]

        return self.active_tracks(), crossings

    def _match_stage(
        self,
        dets: list[Detection],
        predicted: dict[int, Detection],
        w: int,
        h: int,
        matched_tracks: set[int],
        now_s: float,
        crossings: list[CrossingEvent],
        *,
        allow_new: bool = True,
    ) -> list[Detection]:
        if not dets:
            return []
        candidates_tids = [tid for tid in self._tracks if tid not in matched_tracks]
        pairs: list[tuple[float, int, int]] = []
        for d_idx, det in enumerate(dets):
            dcx, dcy = det.cx / w, det.cy / h
            for tid in candidates_tids:
                pred = predicted[tid]
                iou_val = _iou(det, pred)
                dist = math.hypot(dcx - pred.cx / w, dcy - pred.cy / h)
                if iou_val >= self.iou_threshold or dist <= 0.22:
                    score = iou_val - 0.5 * dist
                    pairs.append((score, tid, d_idx))
        pairs.sort(key=lambda item: item[0], reverse=True)

        used_dets: set[int] = set()
        for _, tid, d_idx in pairs:
            if tid in matched_tracks or d_idx in used_dets:
                continue
            matched_tracks.add(tid)
            used_dets.add(d_idx)
            self._update_matched(self._tracks[tid], dets[d_idx], w, h, now_s, crossings)
        return [d for i, d in enumerate(dets) if i not in used_dets] if allow_new else []

    def _update_matched(
        self,
        st: _TrackInternal,
        det: Detection,
        w: int,
        h: int,
        now_s: float,
        crossings: list[CrossingEvent],
    ) -> None:
        track = st.track
        ncx, ncy = det.cx / w, det.cy / h
        if track.history:
            prev_t, prev_x, prev_y = track.history[-1]
            dt = max(1e-3, now_s - prev_t)
            st.vx = 0.6 * st.vx + 0.4 * ((ncx - prev_x) / dt)
            st.vy = 0.6 * st.vy + 0.4 * ((ncy - prev_y) / dt)
        track.bbox = det
        track.last_seen = now_s
        track.hits += 1
        track.misses = 0
        if track.hits >= self.confirm_hits:
            track.state = "CONFIRMED"
        track.history.append((now_s, ncx, ncy))
        if len(track.history) > 60:
            track.history.pop(0)
        st.last_good_conf = det.confidence

        track.in_roi = self.roi[0] <= ncx <= self.roi[2] and self.roi[1] <= ncy <= self.roi[3]
        if track.in_roi:
            track.dwell_seconds = max(0.0, now_s - track.first_seen)

        dist = _signed_side(ncx, ncy, self.virtual_line)
        if abs(dist) >= self.line_hysteresis:
            new_side = 1 if dist > 0 else -1
            if st.committed_side is None:
                st.committed_side = new_side
            elif new_side != st.committed_side:
                if new_side == self.entry_sign:
                    track.direction = "IN"
                    track.crossed_in = True
                    if track.state == "CONFIRMED":
                        crossings.append(
                            CrossingEvent(
                                kind="PERSON_ENTERED",
                                track_id=track.track_id,
                                confidence=det.confidence,
                                timestamp=now_s,
                            )
                        )
                else:
                    track.direction = "OUT"
                    track.crossed_out = True
                    if track.state == "CONFIRMED":
                        crossings.append(
                            CrossingEvent(
                                kind="PERSON_EXITED",
                                track_id=track.track_id,
                                confidence=det.confidence,
                                timestamp=now_s,
                            )
                        )
                st.committed_side = new_side
        elif abs(st.vy) < 0.03 and abs(st.vx) < 0.03 and track.hits >= 3:
            track.direction = "STATIONARY"
