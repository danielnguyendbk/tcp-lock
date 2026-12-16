"""Unified Camera Source Interface and non-blocking LatestFrameBuffer."""

from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from tcp_lock_ai.types import SourceType


@dataclass(frozen=True)
class CameraFrame:
    image: np.ndarray
    frame_index: int
    timestamp: datetime
    monotonic_s: float
    source_type: SourceType
    byte_size: int = 0


@dataclass(frozen=True)
class CameraHealth:
    camera_id: str
    mode: str
    source_type: SourceType
    online: bool
    paused: bool
    speed: float
    frame_index: int
    total_frames: int | None
    capture_fps: float
    bandwidth_kbps: float | None
    last_frame_at: datetime | None
    last_error: str | None = None


class LatestFrameBuffer:
    """Thread-safe bounded queue keeping only the freshest N frames and counting drops."""

    def __init__(self, max_size: int = 1):
        self.max_size = max(1, max_size)
        self._buf: deque[CameraFrame] = deque()
        self._lock = threading.Lock()
        self.dropped_frames = 0

    def push(self, frame: CameraFrame) -> None:
        with self._lock:
            while len(self._buf) >= self.max_size:
                self._buf.popleft()
                self.dropped_frames += 1
            self._buf.append(frame)

    def pop_latest(self) -> CameraFrame | None:
        with self._lock:
            if not self._buf:
                return None
            while len(self._buf) > 1:
                self._buf.popleft()
                self.dropped_frames += 1
            return self._buf.popleft()

    def peek_latest(self) -> CameraFrame | None:
        with self._lock:
            return self._buf[-1] if self._buf else None

    def clear(self) -> None:
        with self._lock:
            self._buf.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._buf)


class CameraSource(ABC):
    source_type: SourceType = "VIDEO_SIMULATION"
    mode_name: str = "video_file"

    def __init__(self, camera_id: str = "CAM-001", target_size: tuple[int, int] | None = None):
        self.camera_id = camera_id
        self.target_size = target_size
        self._paused = False
        self._speed = 1.0
        self._frame_index = 0
        self._last_frame: CameraFrame | None = None
        self._last_frame_at: datetime | None = None
        self._last_error: str | None = None
        self._online = False
        self._manual_offline = False
        self._io_lock = threading.RLock()
        self._fps_window: deque[float] = deque(maxlen=30)
        self._bytes_window: deque[tuple[float, int]] = deque(maxlen=30)

    @abstractmethod
    def open(self) -> bool: ...

    @abstractmethod
    def _read_raw(self) -> tuple[np.ndarray | None, int]: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def reset(self) -> None: ...

    @property
    def total_frames(self) -> int | None:
        return None

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def set_speed(self, speed: float) -> None:
        self._speed = max(0.25, min(8.0, float(speed)))

    def _record_sample(self, image: np.ndarray, byte_size: int) -> CameraFrame:
        now = datetime.now(UTC)
        mono = time.monotonic()
        self._fps_window.append(mono)
        if byte_size > 0:
            self._bytes_window.append((mono, byte_size))
        self._frame_index += 1
        self._last_frame_at = now
        self._online = True
        self._last_error = None
        frame = CameraFrame(
            image=image,
            frame_index=self._frame_index,
            timestamp=now,
            monotonic_s=mono,
            source_type=self.source_type,
            byte_size=byte_size,
        )
        self._last_frame = frame
        return frame

    def disconnect(self) -> None:
        with self._io_lock:
            self._manual_offline = True
            self.close()
            self._last_error = "Camera manually disconnected"

    def reconnect(self) -> bool:
        with self._io_lock:
            self._manual_offline = False
            self._last_error = None
            return self.open()

    def read(self) -> CameraFrame | None:
        with self._io_lock:
            if self._manual_offline:
                return None
            if self._paused and self._last_frame is not None:
                return self._last_frame
            img, byte_size = self._read_raw()
            if img is None:
                return None
            return self._record_sample(img, byte_size)

    def _calc_fps(self) -> float:
        if len(self._fps_window) < 2:
            return 0.0
        span = self._fps_window[-1] - self._fps_window[0]
        return round((len(self._fps_window) - 1) / span, 2) if span > 0 else 0.0

    def _calc_kbps(self) -> float | None:
        if len(self._bytes_window) < 2:
            return None
        span = self._bytes_window[-1][0] - self._bytes_window[0][0]
        total_bytes = sum(b for _, b in self._bytes_window)
        return round((total_bytes * 8.0 / 1000.0) / span, 1) if span > 0 else None

    def health(self) -> CameraHealth:
        return CameraHealth(
            camera_id=self.camera_id,
            mode=self.mode_name,
            source_type=self.source_type,
            online=self._online,
            paused=self._paused,
            speed=self._speed,
            frame_index=self._frame_index,
            total_frames=self.total_frames,
            capture_fps=self._calc_fps(),
            bandwidth_kbps=self._calc_kbps(),
            last_frame_at=self._last_frame_at,
            last_error=self._last_error,
        )
