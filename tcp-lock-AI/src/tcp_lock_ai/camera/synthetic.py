"""SYNTHETIC_EVENTS simulation source strictly labeled as SYNTHETIC_SIMULATION."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

import numpy as np

from tcp_lock_ai.camera.base import CameraSource
from tcp_lock_ai.types import SourceType

SyntheticKind = str


@dataclass(frozen=True)
class SyntheticEventSpec:
    kind: SyntheticKind
    track_id: int | None = None
    person_count: int | None = None
    dwell_seconds: float | None = None
    confidence: float = 0.99
    meta: dict = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class SyntheticEventSource(CameraSource):
    """Generates explicit synthetic simulation frames/events for policy & UI integration tests."""

    source_type: SourceType = "SYNTHETIC_SIMULATION"
    mode_name = "synthetic_events"

    def __init__(self, *, camera_id: str = "CAM-001", target_size: tuple[int, int] = (640, 480)):
        super().__init__(camera_id=camera_id, target_size=target_size)
        self._queue: deque[SyntheticEventSpec] = deque()

    def open(self) -> bool:
        self._online = True
        self._last_error = None
        return True

    def enqueue(self, spec: SyntheticEventSpec) -> None:
        self._queue.append(spec)

    def pop_event(self) -> SyntheticEventSpec | None:
        return self._queue.popleft() if self._queue else None

    def _read_raw(self) -> tuple[np.ndarray | None, int]:
        if not self._online:
            return None, 0
        w, h = self.target_size or (640, 480)
        canvas = np.zeros((h, w, 3), dtype=np.uint8)
        return canvas, 0

    def disconnect(self) -> None:
        self._online = False
        self._last_error = "SYNTHETIC_CAMERA_DISCONNECTED"

    def reconnect(self) -> None:
        self._online = True
        self._last_error = None

    def reset(self) -> None:
        self._queue.clear()
        self._frame_index = 0
        self._last_frame = None

    def close(self) -> None:
        self._online = False

