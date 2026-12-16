"""IMAGE_SEQUENCE Camera Source Adapter for enrollment, verification, and dataset replay."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from tcp_lock_ai.camera.base import CameraSource
from tcp_lock_ai.types import SourceType

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


class ImageSequenceCamera(CameraSource):
    source_type: SourceType = "VIDEO_SIMULATION"
    mode_name = "image_sequence"

    def __init__(
        self,
        source: str | Path | list[Path],
        *,
        camera_id: str = "CAM-001",
        target_size: tuple[int, int] | None = None,
        loop: bool = True,
    ):
        super().__init__(camera_id=camera_id, target_size=target_size)
        self.source = source
        self.loop = loop
        self._paths: list[Path] = []
        self._cursor = 0

    @property
    def total_frames(self) -> int | None:
        return len(self._paths)

    def open(self) -> bool:
        with self._io_lock:
            self._manual_offline = False
            if isinstance(self.source, list):
                self._paths = [Path(p) for p in self.source if Path(p).is_file()]
            else:
                root = Path(self.source)
                if root.is_file():
                    self._paths = [root]
                elif root.is_dir():
                    self._paths = sorted(
                        p for p in root.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
                    )
                else:
                    self._paths = []
            self._cursor = 0
            if not self._paths:
                self._online = False
                self._last_error = f"No images found in {self.source}"
                return False
            self._online = True
            self._last_error = None
            return True

    def _read_raw(self) -> tuple[np.ndarray | None, int]:
        with self._io_lock:
            if self._manual_offline:
                return None, 0
            if not self._paths and not self.open():
                return None, 0
            if self._cursor >= len(self._paths):
                if not self.loop:
                    self._online = False
                    return None, 0
                self._cursor = 0
            path = self._paths[self._cursor]
            self._cursor += 1
            raw = path.read_bytes()
            img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                self._last_error = f"Corrupt image: {path.name}"
                return None, 0
            if self.target_size is not None and (img.shape[1], img.shape[0]) != self.target_size:
                img = cv2.resize(img, self.target_size, interpolation=cv2.INTER_AREA)
            return img, len(raw)

    def reset(self) -> None:
        with self._io_lock:
            self._cursor = 0
            self._frame_index = 0
            self._last_frame = None

    def close(self) -> None:
        with self._io_lock:
            self._online = False
