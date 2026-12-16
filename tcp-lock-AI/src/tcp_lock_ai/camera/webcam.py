"""WEBCAM optional Camera Source Adapter (deferred/optional)."""

from __future__ import annotations

import cv2
import numpy as np

from tcp_lock_ai.camera.base import CameraSource
from tcp_lock_ai.types import SourceType


class WebcamCamera(CameraSource):
    source_type: SourceType = "LIVE_CAMERA"
    mode_name = "webcam"

    def __init__(self, device_index: int = 0, *, camera_id: str = "CAM-001", target_size: tuple[int, int] | None = None):
        super().__init__(camera_id=camera_id, target_size=target_size)
        self.device_index = device_index
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> bool:
        self.close()
        cap = cv2.VideoCapture(self.device_index)
        if not cap.isOpened():
            self._online = False
            self._last_error = f"Webcam index {self.device_index} unavailable"
            return False
        self._cap = cap
        self._online = True
        self._last_error = None
        return True

    def _read_raw(self) -> tuple[np.ndarray | None, int]:
        if self._cap is None:
            return None, 0
        ok, frame = self._cap.read()
        if not ok:
            self._online = False
            self._last_error = "Webcam read failed"
            return None, 0
        if self.target_size is not None and (frame.shape[1], frame.shape[0]) != self.target_size:
            frame = cv2.resize(frame, self.target_size, interpolation=cv2.INTER_AREA)
        return frame, int(frame.nbytes)

    def reset(self) -> None:
        self._frame_index = 0

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._online = False

