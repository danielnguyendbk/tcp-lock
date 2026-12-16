"""Camera Source Abstraction factory."""

from __future__ import annotations

from tcp_lock_ai.camera.base import (
    CameraFrame,
    CameraHealth,
    CameraSource,
    LatestFrameBuffer,
)
from tcp_lock_ai.camera.esp32_cam import Esp32CamCamera
from tcp_lock_ai.camera.image_sequence import ImageSequenceCamera
from tcp_lock_ai.camera.synthetic import SyntheticEventSource, SyntheticEventSpec
from tcp_lock_ai.camera.video_file import VideoFileCamera
from tcp_lock_ai.camera.webcam import WebcamCamera
from tcp_lock_ai.config import AIConfig


def create_camera_source(config: AIConfig, camera_id: str = "CAM-001") -> CameraSource:
    size = (config.frame_width, config.frame_height)
    mode = config.camera_source
    if mode == "video_file":
        return VideoFileCamera(config.video_file, camera_id=camera_id, target_size=size)
    if mode == "image_sequence":
        return ImageSequenceCamera(config.image_sequence_dir, camera_id=camera_id, target_size=size)
    if mode == "synthetic_events":
        return SyntheticEventSource(camera_id=camera_id, target_size=size)
    if mode == "webcam":
        idx = int(config.camera_url) if config.camera_url.isdigit() else 0
        return WebcamCamera(idx, camera_id=camera_id, target_size=size)
    if mode == "esp32_cam":
        return Esp32CamCamera(config.camera_url, camera_id=camera_id, target_size=size)
    raise ValueError(f"Unsupported CAMERA_SOURCE: {mode}")


__all__ = [
    "CameraFrame",
    "CameraHealth",
    "CameraSource",
    "Esp32CamCamera",
    "ImageSequenceCamera",
    "LatestFrameBuffer",
    "SyntheticEventSource",
    "SyntheticEventSpec",
    "VideoFileCamera",
    "WebcamCamera",
    "create_camera_source",
]
