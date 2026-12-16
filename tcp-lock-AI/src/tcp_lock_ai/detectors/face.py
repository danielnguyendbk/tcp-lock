"""OpenCV Zoo YuNet face detector + SFace 1:1 embedding & verification."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import cv2
import numpy as np

from tcp_lock_ai.types import Detection, FaceSampleResult, FaceVerificationResult


class FacePipeline:
    """Thread-safe singleton-friendly wrapper around YuNet + SFace (CPU)."""

    def __init__(
        self,
        yunet_path: str | Path,
        sface_path: str | Path,
        *,
        score_threshold: float = 0.70,
        nms_threshold: float = 0.30,
        min_face_px: int = 40,
        min_blur_var: float = 25.0,
    ):
        self.yunet_path = str(yunet_path)
        self.sface_path = str(sface_path)
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.min_face_px = min_face_px
        self.min_blur_var = min_blur_var
        self._lock = threading.RLock()
        self._detector = None
        self._recognizer = None
        self._input_size: tuple[int, int] = (320, 320)

    def warmup(self) -> None:
        self._ensure_loaded((320, 320))
        blank = np.zeros((320, 320, 3), dtype=np.uint8)
        with self._lock:
            self._detector.detect(blank)

    def _ensure_loaded(self, size: tuple[int, int]) -> None:
        with self._lock:
            if self._detector is None:
                if not Path(self.yunet_path).exists():
                    raise FileNotFoundError(f"YuNet model missing: {self.yunet_path}")
                if not Path(self.sface_path).exists():
                    raise FileNotFoundError(f"SFace model missing: {self.sface_path}")
                self._detector = cv2.FaceDetectorYN.create(
                    self.yunet_path, "", size, self.score_threshold, self.nms_threshold, 5000
                )
                self._recognizer = cv2.FaceRecognizerSF.create(self.sface_path, "")
                self._input_size = size
            elif self._input_size != size:
                self._detector.setInputSize(size)
                self._input_size = size

    def extract(self, frame: np.ndarray) -> FaceSampleResult:
        if frame is None or frame.size == 0:
            return FaceSampleResult(ok=False, reason="EMPTY_FRAME")
        h, w = frame.shape[:2]
        t0 = time.perf_counter()
        self._ensure_loaded((w, h))
        with self._lock:
            _, faces = self._detector.detect(frame)
            if faces is None or len(faces) == 0:
                return FaceSampleResult(
                    ok=False, reason="NO_FACE", face_count=0, latency_ms=(time.perf_counter() - t0) * 1000
                )
            if len(faces) > 1:
                return FaceSampleResult(
                    ok=False,
                    reason="MULTIPLE_FACES",
                    face_count=len(faces),
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )
            face = faces[0]
            fx, fy, fw, fh = [float(v) for v in face[:4]]
            conf = float(face[-1])
            det = Detection(x1=fx, y1=fy, x2=fx + fw, y2=fy + fh, confidence=conf, label="face")
            if min(fw, fh) < self.min_face_px:
                return FaceSampleResult(
                    ok=False,
                    reason="FACE_TOO_SMALL",
                    face_count=1,
                    face_box=det,
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )
            x1, y1 = max(0, int(fx)), max(0, int(fy))
            x2, y2 = min(w, int(fx + fw)), min(h, int(fy + fh))
            crop = frame[y1:y2, x1:x2]
            if crop.size == 0:
                return FaceSampleResult(
                    ok=False, reason="FACE_OUT_OF_BOUNDS", face_count=1, latency_ms=(time.perf_counter() - t0) * 1000
                )
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            blur_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if blur_var < self.min_blur_var:
                return FaceSampleResult(
                    ok=False,
                    reason="IMAGE_TOO_BLURRY",
                    face_count=1,
                    face_box=det,
                    blur_score=round(blur_var, 2),
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )
            aligned = self._recognizer.alignCrop(frame, face)
            feature = self._recognizer.feature(aligned).astype(np.float32)
        quality = round(min(1.0, (min(fw, fh) / 120.0) * 0.5 + min(1.0, blur_var / 150.0) * 0.5), 3)
        return FaceSampleResult(
            ok=True,
            reason="FACE_CAPTURED",
            face_count=1,
            face_box=det,
            blur_score=round(blur_var, 2),
            quality_score=quality,
            embedding=feature.tobytes(),
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

    def similarity(self, emb_a: bytes, emb_b: bytes) -> float:
        a = np.frombuffer(emb_a, dtype=np.float32).reshape(1, -1)
        b = np.frombuffer(emb_b, dtype=np.float32).reshape(1, -1)
        with self._lock:
            self._ensure_loaded(self._input_size)
            return float(self._recognizer.match(a, b, cv2.FaceRecognizerSF_FR_COSINE))

    def verify(
        self, frame: np.ndarray, templates: list[bytes], *, threshold: float = 0.40
    ) -> FaceVerificationResult:
        if not templates:
            return FaceVerificationResult(matched=False, reason="FACE_NOT_ENROLLED", threshold=threshold)
        sample = self.extract(frame)
        if not sample.ok or sample.embedding is None:
            return FaceVerificationResult(
                matched=False,
                reason=sample.reason,
                similarity=None,
                threshold=threshold,
                face_count=sample.face_count,
                latency_ms=sample.latency_ms,
            )
        t_cmp = time.perf_counter()
        best = max(self.similarity(sample.embedding, tpl) for tpl in templates)
        total_ms = round(sample.latency_ms + (time.perf_counter() - t_cmp) * 1000, 2)
        matched = best >= threshold
        return FaceVerificationResult(
            matched=matched,
            reason="FACE_MATCHED" if matched else "FACE_MISMATCHED",
            similarity=round(best, 4),
            threshold=threshold,
            face_count=1,
            latency_ms=total_ms,
        )
