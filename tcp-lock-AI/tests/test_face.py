"""Real YuNet + SFace tests: capture quality checks, multi-face rejection, and 1:1 matching."""

from __future__ import annotations

import cv2
import numpy as np
from tcp_lock_ai.config import ASSETS_DIR, MODELS_DIR
from tcp_lock_ai.detectors import FacePipeline


def _pipeline() -> FacePipeline:
    return FacePipeline(
        MODELS_DIR / "face_detection_yunet_2023mar.onnx",
        MODELS_DIR / "face_recognition_sface_2021dec.onnx",
        min_face_px=30,
        min_blur_var=12.0,
    )


def test_face_extract_edge_cases_and_1v1_verification():
    fp = _pipeline()
    fp.warmup()

    # Blank frame -> NO_FACE
    blank = np.zeros((320, 320, 3), dtype=np.uint8)
    assert fp.extract(blank).reason == "NO_FACE"

    lena = cv2.imread(str(ASSETS_DIR / "images" / "lena.jpg"))
    sdemo = cv2.imread(str(ASSETS_DIR / "images" / "sface_demo.jpg"))
    sdemo_left = sdemo[:, : sdemo.shape[1] // 2]

    # Single clear face enrollment + blurry rejection
    r_lena = fp.extract(lena)
    assert r_lena.ok and r_lena.embedding is not None and r_lena.face_count == 1
    blurry = cv2.GaussianBlur(lena, (35, 35), 12.0)
    r_blur = fp.extract(blurry)
    assert not r_blur.ok and r_blur.reason in {"IMAGE_TOO_BLURRY", "NO_FACE"}

    # Too-small face rejection
    tiny_pipe = FacePipeline(
        MODELS_DIR / "face_detection_yunet_2023mar.onnx",
        MODELS_DIR / "face_recognition_sface_2021dec.onnx",
        min_face_px=250,
    )
    assert tiny_pipe.extract(cv2.resize(sdemo_left, (320, 320))).reason == "FACE_TOO_SMALL"

    # Multi-face rejection
    lena_resized = cv2.resize(lena, (sdemo_left.shape[1], sdemo_left.shape[0]))
    two_faces = np.hstack([lena_resized, sdemo_left])
    r_multi = fp.extract(two_faces)
    assert not r_multi.ok and r_multi.reason == "MULTIPLE_FACES" and r_multi.face_count >= 2

    # 1:1 Match vs Mismatch with configurable threshold
    r_demo = fp.extract(sdemo_left)
    assert r_demo.ok and r_demo.embedding is not None
    same = fp.verify(cv2.convertScaleAbs(lena, alpha=1.12, beta=8), [r_lena.embedding], threshold=0.40)
    assert same.matched and same.reason == "FACE_MATCHED" and (same.similarity or 0) >= 0.40
    diff = fp.verify(sdemo_left, [r_lena.embedding], threshold=0.40)
    assert not diff.matched and diff.reason == "FACE_MISMATCHED" and (diff.similarity or 1) < 0.40
