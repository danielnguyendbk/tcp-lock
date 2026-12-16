"""OpenCV Zoo MediaPipe Person Detector (224x224) wrapper for Phase 2 Pilot benchmark."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import cv2
import numpy as np

from tcp_lock_ai.types import Detection


def _mediapipe_anchors() -> np.ndarray:
    anchors: list[list[float]] = []
    # 14x14 (6 anchors/cell = 1176) + 7x7 (22 anchors/cell = 1078) -> 2254 anchors
    for grid, count in ((14, 6), (7, 22)):
        for y in range(grid):
            cy = (y + 0.5) / grid
            for x in range(grid):
                cx = (x + 0.5) / grid
                for _ in range(count):
                    anchors.append([cx, cy])
    return np.array(anchors, dtype=np.float32)


class MediaPipePersonDetector:
    name = "MPPersonDet-224(opencv_dnn)"

    def __init__(self, model_path: str | Path, *, conf_threshold: float = 0.50, nms_threshold: float = 0.30):
        self.model_path = str(model_path)
        self.conf_threshold = conf_threshold
        self.nms_threshold = nms_threshold
        self.input_size = (224, 224)
        self._lock = threading.Lock()
        self._net = cv2.dnn.readNet(self.model_path)
        self._net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self._net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        self._anchors = _mediapipe_anchors()

    def warmup(self) -> None:
        blank = np.zeros((224, 224, 3), dtype=np.uint8)
        self.detect(blank)

    def detect(
        self, frame: np.ndarray, roi: tuple[float, float, float, float] | None = None
    ) -> tuple[list[Detection], float]:
        if frame is None or frame.size == 0:
            return [], 0.0
        t0 = time.perf_counter()
        h, w = frame.shape[:2]
        ratio = min(self.input_size[0] / h, self.input_size[1] / w)
        nh, nw = int(h * ratio), int(w * ratio)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).astype(np.float32) / 127.5 - 1.0
        resized = cv2.resize(rgb, (nw, nh))
        left = (self.input_size[1] - nw) // 2
        top = (self.input_size[0] - nh) // 2
        padded = cv2.copyMakeBorder(
            resized,
            top,
            self.input_size[0] - nh - top,
            left,
            self.input_size[1] - nw - left,
            cv2.BORDER_CONSTANT,
            value=(0.0, 0.0, 0.0),
        )
        blob = np.transpose(padded, (2, 0, 1))[np.newaxis, :, :, :]
        with self._lock:
            self._net.setInput(np.ascontiguousarray(blob))
            out = self._net.forward(self._net.getUnconnectedOutLayersNames())
        # Identify score vs bbox tensors cleanly by last dim
        if out[0].shape[-1] == 1:
            logits, box_raw = out[0][0, :, 0], out[1][0, :, :4]
        else:
            box_raw, logits = out[0][0, :, :4], out[1][0, :, 0]
        scores = 1.0 / (1.0 + np.exp(-np.clip(logits.astype(np.float64), -50.0, 50.0)))
        mask = scores >= self.conf_threshold
        if not np.any(mask):
            return [], round((time.perf_counter() - t0) * 1000, 2)
        cx = box_raw[mask, 0] / self.input_size[1] + self._anchors[mask, 0]
        cy = box_raw[mask, 1] / self.input_size[0] + self._anchors[mask, 1]
        bw = box_raw[mask, 2] / self.input_size[1]
        bh = box_raw[mask, 3] / self.input_size[0]
        scale = max(w, h)
        pad_x = left / ratio
        pad_y = top / ratio
        x1 = (cx - bw / 2.0) * scale - pad_x
        y1 = (cy - bh / 2.0) * scale - pad_y
        wb = bw * scale
        hb = bh * scale
        boxes_xywh = np.stack([x1, y1, wb, hb], axis=1).tolist()
        sel_scores = scores[mask].tolist()
        keep = cv2.dnn.NMSBoxes(boxes_xywh, sel_scores, self.conf_threshold, self.nms_threshold)
        results: list[Detection] = []
        if len(keep) > 0:
            for idx in np.asarray(keep).reshape(-1):
                bx1 = max(0.0, float(x1[idx]))
                by1 = max(0.0, float(y1[idx]))
                bx2 = min(float(w), bx1 + float(wb[idx]))
                by2 = min(float(h), by1 + float(hb[idx]))
                det = Detection(x1=bx1, y1=by1, x2=bx2, y2=by2, confidence=round(float(sel_scores[idx]), 4))
                if roi is not None:
                    ncx = det.cx / max(1, w)
                    ncy = det.cy / max(1, h)
                    if not (roi[0] <= ncx <= roi[2] and roi[1] <= ncy <= roi[3]):
                        continue
                results.append(det)
        return results, round((time.perf_counter() - t0) * 1000, 2)

