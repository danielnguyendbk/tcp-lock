"""YOLOX Person Detector supporting both ONNX Runtime CPU and OpenCV DNN CPU."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from tcp_lock_ai.types import Detection


class YOLOXPersonDetector:
    """OpenCV Zoo YOLOX detector filtered to COCO class 0 (person)."""

    def __init__(
        self,
        model_path: str | Path,
        *,
        runtime: Literal["auto", "onnxruntime", "opencv_dnn"] = "auto",
        conf_threshold: float = 0.45,
        nms_threshold: float = 0.45,
        cpu_threads: int = 4,
    ):
        self.model_path = str(model_path)
        self.conf_threshold = conf_threshold
        self.nms_threshold = nms_threshold
        self.cpu_threads = max(1, cpu_threads)
        self.input_size = (640, 640)
        self.strides = (8, 16, 32)
        self._lock = threading.Lock()
        self._grids, self._expanded_strides = self._build_anchors()
        self._ort = None
        self._ort_input = "images"
        self._dnn = None
        self.runtime_used = self._select_runtime(runtime)

    @property
    def name(self) -> str:
        return f"YOLOX-{Path(self.model_path).stem}({self.runtime_used})"

    def _select_runtime(self, runtime: str) -> str:
        if runtime in {"auto", "onnxruntime"}:
            try:
                import onnxruntime as ort

                opts = ort.SessionOptions()
                opts.intra_op_num_threads = self.cpu_threads
                opts.inter_op_num_threads = 1
                opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
                opts.add_session_config_entry("session.inter_op.allow_spinning", "0")
                opts.log_severity_level = 3
                sess = ort.InferenceSession(self.model_path, sess_options=opts, providers=["CPUExecutionProvider"])
                # Test dummy forward so OpenCV custom-quantized ops fall back to cv2.dnn cleanly if unsupported
                dummy = np.zeros((1, 3, self.input_size[0], self.input_size[1]), dtype=np.float32)
                self._ort_input = sess.get_inputs()[0].name
                sess.run(None, {self._ort_input: dummy})
                self._ort = sess
                return "onnxruntime"
            except Exception:
                if runtime == "onnxruntime":
                    raise
        net = cv2.dnn.readNet(self.model_path)
        net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        self._dnn = net
        return "opencv_dnn"

    def _build_anchors(self) -> tuple[np.ndarray, np.ndarray]:
        grids = []
        strides = []
        for stride in self.strides:
            hs = self.input_size[0] // stride
            ws = self.input_size[1] // stride
            xv, yv = np.meshgrid(np.arange(ws), np.arange(hs))
            grid = np.stack((xv, yv), 2).reshape(1, -1, 2)
            grids.append(grid)
            strides.append(np.full((*grid.shape[:2], 1), stride, dtype=np.float32))
        return np.concatenate(grids, axis=1).astype(np.float32), np.concatenate(strides, axis=1)

    def warmup(self) -> None:
        blank = np.zeros((self.input_size[0], self.input_size[1], 3), dtype=np.uint8)
        self.detect(blank)

    def _preprocess(self, frame: np.ndarray) -> tuple[np.ndarray, float]:
        th, tw = self.input_size
        h, w = frame.shape[:2]
        ratio = min(th / h, tw / w)
        nw, nh = int(w * ratio), int(h * ratio)
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR).astype(np.float32)
        padded = np.full((th, tw, 3), 114.0, dtype=np.float32)
        padded[:nh, :nw] = resized
        blob = np.transpose(padded, (2, 0, 1))[np.newaxis, :, :, :]
        return np.ascontiguousarray(blob), ratio

    def detect(
        self, frame: np.ndarray, roi: tuple[float, float, float, float] | None = None
    ) -> tuple[list[Detection], float]:
        if frame is None or frame.size == 0:
            return [], 0.0
        t0 = time.perf_counter()
        blob, ratio = self._preprocess(frame)
        with self._lock:
            if self._ort is not None:
                outputs = self._ort.run(None, {self._ort_input: blob})[0]
            else:
                assert self._dnn is not None
                self._dnn.setInput(blob)
                outputs = self._dnn.forward()
        dets = self._postprocess(outputs[0], ratio, frame.shape[1], frame.shape[0], roi)
        return dets, round((time.perf_counter() - t0) * 1000, 2)

    def _postprocess(
        self,
        raw: np.ndarray,
        ratio: float,
        img_w: int,
        img_h: int,
        roi: tuple[float, float, float, float] | None,
    ) -> list[Detection]:
        dets = raw.copy()
        dets[:, :2] = (dets[:, :2] + self._grids[0]) * self._expanded_strides[0]
        dets[:, 2:4] = np.exp(np.clip(dets[:, 2:4], -20.0, 20.0)) * self._expanded_strides[0]

        person_scores = dets[:, 4] * dets[:, 5]  # COCO class 0 == person
        mask = person_scores >= self.conf_threshold
        if not np.any(mask):
            return []
        filtered = dets[mask]
        scores = person_scores[mask]

        cx, cy, bw, bh = filtered[:, 0], filtered[:, 1], filtered[:, 2], filtered[:, 3]
        x1 = (cx - bw / 2.0) / ratio
        y1 = (cy - bh / 2.0) / ratio
        w_box = bw / ratio
        h_box = bh / ratio

        boxes_xywh = np.stack([x1, y1, w_box, h_box], axis=1).tolist()
        keep = cv2.dnn.NMSBoxes(boxes_xywh, scores.tolist(), self.conf_threshold, self.nms_threshold)
        if len(keep) == 0:
            return []

        results: list[Detection] = []
        for idx in np.asarray(keep).reshape(-1):
            bx1 = max(0.0, float(x1[idx]))
            by1 = max(0.0, float(y1[idx]))
            bx2 = min(float(img_w), bx1 + float(w_box[idx]))
            by2 = min(float(img_h), by1 + float(h_box[idx]))
            det = Detection(x1=bx1, y1=by1, x2=bx2, y2=by2, confidence=round(float(scores[idx]), 4))
            if roi is not None:
                ncx = det.cx / max(1, img_w)
                ncy = det.cy / max(1, img_h)
                if not (roi[0] <= ncx <= roi[2] and roi[1] <= ncy <= roi[3]):
                    continue
            results.append(det)
        return results

