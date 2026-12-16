"""Fetch official OpenCV Zoo ONNX models and OpenCV sample media for simulation & benchmark."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
VIDEOS_DIR = ROOT / "assets" / "videos"
IMAGES_DIR = ROOT / "assets" / "images"

ASSETS: list[tuple[Path, str]] = [
    (
        MODELS_DIR / "face_detection_yunet_2023mar.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    ),
    (
        MODELS_DIR / "face_recognition_sface_2021dec.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    ),
    (
        MODELS_DIR / "face_recognition_sface_2021dec_int8bq.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec_int8bq.onnx",
    ),
    (
        MODELS_DIR / "object_detection_yolox_2022nov.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/object_detection_yolox/object_detection_yolox_2022nov.onnx",
    ),
    (
        MODELS_DIR / "object_detection_yolox_2022nov_int8bq.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/object_detection_yolox/object_detection_yolox_2022nov_int8bq.onnx",
    ),
    (
        MODELS_DIR / "person_detection_mediapipe_2023mar.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/person_detection_mediapipe/person_detection_mediapipe_2023mar.onnx",
    ),
    (
        VIDEOS_DIR / "vtest.avi",
        "https://github.com/opencv/opencv/raw/4.x/samples/data/vtest.avi",
    ),
    (
        IMAGES_DIR / "lena.jpg",
        "https://github.com/opencv/opencv/raw/4.x/samples/data/lena.jpg",
    ),
    (
        IMAGES_DIR / "messi5.jpg",
        "https://github.com/opencv/opencv/raw/4.x/samples/data/messi5.jpg",
    ),
    (
        IMAGES_DIR / "sface_demo.jpg",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/example_outputs/demo.jpg",
    ),
]


def download_all() -> None:
    for dest, url in ASSETS:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.stat().st_size > 1024:
            print(f"[SKIP] {dest.relative_to(ROOT)} ({dest.stat().st_size:,} bytes)")
            continue
        print(f"[FETCH] {dest.name} ...")
        req = urllib.request.Request(url, headers={"User-Agent": "tcp-lock-ai-fetcher/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
        dest.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()[:12]
        print(f"[OK] {dest.relative_to(ROOT)} ({len(data):,} bytes, sha256:{digest})")


if __name__ == "__main__":
    download_all()

