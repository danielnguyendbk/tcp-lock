"""Classic OpenCV HOG + SVM baseline (safe fallback if OpenCV build omits objdetect HOG)."""

from __future__ import annotations

import time

import cv2
import numpy as np

from tcp_lock_ai.types import Detection


class HOGPersonDetector:
    name = "OpenCV-HOG-CPU"

    def __init__(self, conf_threshold: float = 0.40):
        self.conf_threshold = conf_threshold
        hog_cls = getattr(cv2, "HOGDescriptor", None) or getattr(getattr(cv2, "objdetect", None), "HOGDescriptor", None)
        if hog_cls is None:
            self.hog = None
        else:
            self.hog = hog_cls()
            self.hog.setSVMDetector(hog_cls.getDefaultPeopleDetector())

    def warmup(self) -> None:
        if self.hog is None:
            return
        blank = np.zeros((240, 320, 3), dtype=np.uint8)
        self.hog.detectMultiScale(blank, winStride=(8, 8), padding=(4, 4), scale=1.05)

    def detect(
        self, frame: np.ndarray, roi: tuple[float, float, float, float] | None = None
    ) -> tuple[list[Detection], float]:
        if self.hog is None:
            return [], 0.0
        t0 = time.perf_counter()
        rects, weights = self.hog.detectMultiScale(frame, winStride=(8, 8), padding=(8, 8), scale=1.05)
        h, w = frame.shape[:2]
        out: list[Detection] = []
        for (x, y, bw, bh), wt in zip(rects, weights, strict=False):
            conf = float(1.0 / (1.0 + np.exp(-float(wt))))
            if conf < self.conf_threshold:
                continue
            det = Detection(x1=float(x), y1=float(y), x2=float(x + bw), y2=float(y + bh), confidence=round(conf, 3))
            if roi and not (roi[0] <= det.cx / max(1, w) <= roi[2] and roi[1] <= det.cy / max(1, h) <= roi[3]):
                continue
            out.append(det)
        return out, round((time.perf_counter() - t0) * 1000, 2)
