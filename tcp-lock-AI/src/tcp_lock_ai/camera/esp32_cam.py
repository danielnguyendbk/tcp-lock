"""ESP32_CAM HTTP JPEG snapshot / MJPEG adapter (prepared for Phase 7 hardware)."""

from __future__ import annotations

import time
import urllib.error
import urllib.request

import cv2
import numpy as np

from tcp_lock_ai.camera.base import CameraSource
from tcp_lock_ai.types import SourceType


class Esp32CamCamera(CameraSource):
    source_type: SourceType = "LIVE_CAMERA"
    mode_name = "esp32_cam"

    def __init__(
        self,
        url: str,
        *,
        camera_id: str = "CAM-001",
        target_size: tuple[int, int] | None = None,
        timeout_s: float = 2.5,
        reconnect_backoff_s: float = 2.0,
    ):
        super().__init__(camera_id=camera_id, target_size=target_size)
        self.url = url.strip()
        self.timeout_s = timeout_s
        self.reconnect_backoff_s = reconnect_backoff_s
        self._last_attempt_mono = 0.0
        self._mjpeg_stream = None
        self._mjpeg_buf = bytearray()

    def open(self) -> bool:
        with self._io_lock:
            self._manual_offline = False
            if not self.url:
                self._online = False
                self._last_error = "CAMERA_URL is empty for esp32_cam source"
                return False
            self._last_error = None
            self._online = False
            return True

    def _is_mjpeg(self) -> bool:
        return self.url.lower().endswith((":81/stream", "/stream", ".mjpg", ".mjpeg"))

    def _read_snapshot(self) -> tuple[np.ndarray | None, int]:
        req = urllib.request.Request(self.url, headers={"User-Agent": "tcp-lock-ai/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            payload = resp.read()
        img = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Invalid JPEG frame from ESP32-CAM")
        return img, len(payload)

    def _read_mjpeg(self) -> tuple[np.ndarray | None, int]:
        if self._mjpeg_stream is None:
            req = urllib.request.Request(self.url, headers={"User-Agent": "tcp-lock-ai/1.0"})
            self._mjpeg_stream = urllib.request.urlopen(req, timeout=self.timeout_s)
            self._mjpeg_buf.clear()
        for _ in range(128):
            chunk = self._mjpeg_stream.read(8192)
            if not chunk:
                raise ConnectionError("ESP32-CAM MJPEG stream ended")
            self._mjpeg_buf.extend(chunk)
            start = self._mjpeg_buf.find(b"\xff\xd8")
            if start != -1:
                end = self._mjpeg_buf.find(b"\xff\xd9", start + 2)
                if end != -1:
                    jpeg = bytes(self._mjpeg_buf[start : end + 2])
                    del self._mjpeg_buf[: end + 2]
                    img = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        return img, len(jpeg)
        raise TimeoutError("MJPEG frame boundary timeout")

    def _read_raw(self) -> tuple[np.ndarray | None, int]:
        if self._manual_offline:
            return None, 0
        now = time.monotonic()
        if not self.url:
            self._online = False
            self._last_error = "CAMERA_URL missing"
            return None, 0
        if self._last_error and now - self._last_attempt_mono < self.reconnect_backoff_s:
            return None, 0
        self._last_attempt_mono = now
        try:
            img, byte_size = self._read_mjpeg() if self._is_mjpeg() else self._read_snapshot()
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError, OSError) as exc:
            self.close()
            self._last_error = f"ESP32-CAM unreachable: {exc}"
            return None, 0
        if self.target_size is not None and (img.shape[1], img.shape[0]) != self.target_size:
            img = cv2.resize(img, self.target_size, interpolation=cv2.INTER_AREA)
        return img, byte_size

    def reset(self) -> None:
        self.close()
        self._frame_index = 0

    def close(self) -> None:
        if self._mjpeg_stream is not None:
            try:
                self._mjpeg_stream.close()
            except OSError:
                pass
            self._mjpeg_stream = None
        self._mjpeg_buf.clear()
        self._online = False
