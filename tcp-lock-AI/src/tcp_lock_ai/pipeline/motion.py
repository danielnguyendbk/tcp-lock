"""Lightweight ROI motion gating to skip idle background-only frames."""

from __future__ import annotations

import cv2
import numpy as np


class MotionGate:
    """Computes ROI pixel-change ratio on downscaled grayscale frames (<0.5 ms CPU)."""

    def __init__(self, *, diff_threshold: int = 22, min_changed_ratio: float = 0.012):
        self.diff_threshold = diff_threshold
        self.min_changed_ratio = min_changed_ratio
        self._prev_gray: np.ndarray | None = None

    def reset(self) -> None:
        self._prev_gray = None

    def has_motion(
        self, frame: np.ndarray, roi: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    ) -> tuple[bool, float]:
        if frame is None or frame.size == 0:
            return False, 0.0
        h, w = frame.shape[:2]
        x1 = max(0, min(w - 1, int(roi[0] * w)))
        y1 = max(0, min(h - 1, int(roi[1] * h)))
        x2 = max(x1 + 1, min(w, int(roi[2] * w)))
        y2 = max(y1 + 1, min(h, int(roi[3] * h)))
        crop = frame[y1:y2, x1:x2]
        small = cv2.resize(crop, (160, 120), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            self._prev_gray = gray
            return True, 1.0
        delta = cv2.absdiff(self._prev_gray, gray)
        self._prev_gray = gray
        changed = float(np.count_nonzero(delta >= self.diff_threshold)) / float(delta.size)
        return changed >= self.min_changed_ratio, round(changed, 4)

