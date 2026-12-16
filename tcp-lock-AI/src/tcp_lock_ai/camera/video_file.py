"""VIDEO_FILE Camera Source Adapter (MP4/AVI replay, pause, resume, reset, speed)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from tcp_lock_ai.camera.base import CameraSource
from tcp_lock_ai.types import SourceType


class VideoFileCamera(CameraSource):
    source_type: SourceType = "VIDEO_SIMULATION"
    mode_name = "video_file"

    def __init__(
        self,
        video_path: str | Path,
        *,
        camera_id: str = "CAM-001",
        target_size: tuple[int, int] | None = None,
        loop: bool = True,
    ):
        super().__init__(camera_id=camera_id, target_size=target_size)
        self.video_path = Path(video_path)
        self.loop = loop
        self._cap: cv2.VideoCapture | None = None
        self._total_frames: int | None = None
        self.native_fps: float = 10.0

    @property
    def total_frames(self) -> int | None:
        return self._total_frames

    def open(self) -> bool:
        with self._io_lock:
            self._manual_offline = False
            self.close()
            if not self.video_path.exists():
                self._online = False
                self._last_error = f"Video file not found: {self.video_path}"
                return False
            cap = cv2.VideoCapture(str(self.video_path))
            if not cap.isOpened():
                self._online = False
                self._last_error = f"Cannot open video file: {self.video_path}"
                return False
            self._cap = cap
            count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            self._total_frames = count if count > 0 else None
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            self.native_fps = fps if fps > 0.5 else 10.0
            self._online = True
            self._last_error = None
            return True

    def _read_raw(self) -> tuple[np.ndarray | None, int]:
        with self._io_lock:
            if self._manual_offline:
                return None, 0
            if self._cap is None and not self.open():
                return None, 0
            if self._cap is None:
                return None, 0
            ok, frame = self._cap.read()
            if not ok:
                if self.loop:
                    self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = self._cap.read()
                if not ok:
                    self._online = False
                    self._last_error = "End of video stream"
                    return None, 0
            if self.target_size is not None and (frame.shape[1], frame.shape[0]) != self.target_size:
                frame = cv2.resize(frame, self.target_size, interpolation=cv2.INTER_AREA)
            return frame, int(frame.nbytes)

    def reset(self) -> None:
        with self._io_lock:
            self._frame_index = 0
            self._last_frame = None
            if self._cap is not None and self._cap.isOpened():
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    def seek_frame(self, index: int) -> None:
        with self._io_lock:
            if self._cap is not None and self._cap.isOpened():
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, index))
                self._frame_index = max(0, index)

    def close(self) -> None:
        with self._io_lock:
            if self._cap is not None:
                self._cap.release()
                self._cap = None
            self._online = False
