"""Camera Source Interface tests: VideoFile, ImageSequence, Synthetic, LatestFrameBuffer, Esp32Cam HTTP."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import cv2
import numpy as np
from tcp_lock_ai.camera import (
    Esp32CamCamera,
    ImageSequenceCamera,
    LatestFrameBuffer,
    SyntheticEventSource,
    SyntheticEventSpec,
    VideoFileCamera,
)
from tcp_lock_ai.config import ASSETS_DIR


def test_video_file_camera_replay_pause_reset_speed():
    cam = VideoFileCamera(ASSETS_DIR / "videos" / "vtest.avi", target_size=(640, 480), loop=True)
    assert cam.open()
    assert cam.total_frames == 795
    f1 = cam.read()
    assert f1 is not None and f1.image.shape == (480, 640, 3) and f1.source_type == "VIDEO_SIMULATION"
    cam.pause()
    f_paused = cam.read()
    assert f_paused is not None and f_paused.frame_index == f1.frame_index
    cam.resume()
    cam.set_speed(2.0)
    f2 = cam.read()
    assert f2 is not None and f2.frame_index > f1.frame_index
    cam.reset()
    assert cam.health().frame_index == 0
    cam.close()


def test_image_sequence_camera_and_latest_buffer():
    cam = ImageSequenceCamera(ASSETS_DIR / "images", target_size=(320, 240))
    assert cam.open()
    assert cam.total_frames is not None and cam.total_frames >= 3
    buf = LatestFrameBuffer(max_size=1)
    for _ in range(3):
        fr = cam.read()
        assert fr is not None
        buf.push(fr)
    assert buf.dropped_frames == 2
    latest = buf.pop_latest()
    assert latest is not None and latest.frame_index == 3 and buf.size() == 0
    cam.close()


def test_synthetic_source_labels_and_disconnect():
    src = SyntheticEventSource()
    assert src.open()
    assert src.source_type == "SYNTHETIC_SIMULATION"
    src.enqueue(SyntheticEventSpec(kind="PERSON_DETECTED", track_id=7, person_count=1))
    ev = src.pop_event()
    assert ev is not None and ev.kind == "PERSON_DETECTED"
    src.disconnect()
    assert not src.health().online and src.read() is None
    src.reconnect()
    assert src.read() is not None


def test_esp32_cam_http_snapshot_and_timeout_recovery():
    img = np.full((64, 64, 3), 180, dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", img)
    assert ok
    jpeg_bytes = encoded.tobytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(jpeg_bytes)

        def log_message(self, *_args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cam = Esp32CamCamera(f"http://127.0.0.1:{port}/capture", target_size=(64, 64))
        assert cam.open()
        frame = cam.read()
        assert frame is not None and frame.image.shape == (64, 64, 3) and frame.source_type == "LIVE_CAMERA"
        cam.close()
    finally:
        server.shutdown()
        server.server_close()

    dead = Esp32CamCamera("http://127.0.0.1:9/capture", timeout_s=0.3, reconnect_backoff_s=0.1)
    assert dead.open()
    assert dead.read() is None and dead.health().last_error is not None
