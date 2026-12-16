"""Feature flags and environment-driven configuration for Edge AI."""

from __future__ import annotations

from dataclasses import dataclass, field
from os import environ
from pathlib import Path
from typing import Literal

AI_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = AI_ROOT / "models"
ASSETS_DIR = AI_ROOT / "assets"

CameraMode = Literal["video_file", "image_sequence", "synthetic_events", "webcam", "esp32_cam"]
AIRuntime = Literal["auto", "onnxruntime", "opencv_dnn"]


def _flag(name: str, default: bool = False) -> bool:
    raw = environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class AIConfig:
    ai_enabled: bool = field(default_factory=lambda: _flag("AI_ENABLED", False))
    camera_source: CameraMode = field(
        default_factory=lambda: environ.get("CAMERA_SOURCE", "video_file").strip().lower()  # type: ignore[arg-type]
    )
    camera_url: str = field(default_factory=lambda: environ.get("CAMERA_URL", ""))
    video_file: str = field(
        default_factory=lambda: environ.get("VIDEO_FILE", str(ASSETS_DIR / "videos" / "vtest.avi"))
    )
    image_sequence_dir: str = field(
        default_factory=lambda: environ.get("IMAGE_SEQUENCE_DIR", str(ASSETS_DIR / "images"))
    )
    face_verification_enabled: bool = field(
        default_factory=lambda: _flag("FACE_VERIFICATION_ENABLED", False)
    )
    person_detection_enabled: bool = field(
        default_factory=lambda: _flag("PERSON_DETECTION_ENABLED", False)
    )
    loitering_enabled: bool = field(default_factory=lambda: _flag("LOITERING_ENABLED", False))
    tailgating_enabled: bool = field(default_factory=lambda: _flag("TAILGATING_ENABLED", False))
    ai_runtime: AIRuntime = field(
        default_factory=lambda: environ.get("AI_RUNTIME", "auto").strip().lower()  # type: ignore[arg-type]
    )
    ai_device: str = field(default_factory=lambda: environ.get("AI_DEVICE", "cpu"))
    idle_fps: float = field(default_factory=lambda: float(environ.get("AI_IDLE_FPS", "2.0")))
    active_fps: float = field(default_factory=lambda: float(environ.get("AI_ACTIVE_FPS", "10.0")))
    frame_queue_size: int = field(default_factory=lambda: int(environ.get("AI_FRAME_QUEUE_SIZE", "1")))
    evidence_enabled: bool = field(default_factory=lambda: _flag("AI_EVIDENCE_ENABLED", False))
    cpu_threads: int = field(default_factory=lambda: int(environ.get("AI_CPU_THREADS", "4")))
    frame_width: int = field(default_factory=lambda: int(environ.get("AI_FRAME_WIDTH", "640")))
    frame_height: int = field(default_factory=lambda: int(environ.get("AI_FRAME_HEIGHT", "480")))
    face_threshold: float = field(default_factory=lambda: float(environ.get("AI_FACE_THRESHOLD", "0.40")))
    person_confidence: float = field(default_factory=lambda: float(environ.get("AI_PERSON_CONFIDENCE", "0.45")))
    loitering_seconds: float = field(default_factory=lambda: float(environ.get("AI_LOITERING_SECONDS", "15.0")))
    tailgating_window_seconds: float = field(
        default_factory=lambda: float(environ.get("AI_TAILGATING_WINDOW_SECONDS", "12.0"))
    )
    yunet_model: Path = field(
        default_factory=lambda: Path(
            environ.get("AI_YUNET_MODEL", str(MODELS_DIR / "face_detection_yunet_2023mar.onnx"))
        )
    )
    sface_model: Path = field(
        default_factory=lambda: Path(
            environ.get("AI_SFACE_MODEL", str(MODELS_DIR / "face_recognition_sface_2021dec.onnx"))
        )
    )
    person_model: Path = field(
        default_factory=lambda: Path(
            environ.get("AI_PERSON_MODEL", str(MODELS_DIR / "object_detection_yolox_2022nov.onnx"))
        )
    )
