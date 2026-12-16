"""AI detectors package (Face + Person CPU models)."""

from tcp_lock_ai.detectors.face import FacePipeline
from tcp_lock_ai.detectors.person_hog import HOGPersonDetector
from tcp_lock_ai.detectors.person_mediapipe import MediaPipePersonDetector
from tcp_lock_ai.detectors.person_yolox import YOLOXPersonDetector

__all__ = [
    "FacePipeline",
    "HOGPersonDetector",
    "MediaPipePersonDetector",
    "YOLOXPersonDetector",
]

