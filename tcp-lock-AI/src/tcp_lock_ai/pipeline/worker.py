"""Event-driven AI Worker managing capture thread, adaptive FPS, ROI motion gating, tracking, and face auth."""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
import psutil

from tcp_lock_ai.camera import (
    CameraFrame,
    CameraHealth,
    CameraSource,
    LatestFrameBuffer,
    SyntheticEventSource,
    create_camera_source,
)
from tcp_lock_ai.config import AIConfig
from tcp_lock_ai.detectors import FacePipeline, YOLOXPersonDetector
from tcp_lock_ai.pipeline.motion import MotionGate
from tcp_lock_ai.tracking import ByteStyleTracker, LoiteringDetector, TailgatingMonitor
from tcp_lock_ai.types import (
    Detection,
    FaceSampleResult,
    FaceVerificationResult,
    RuntimeMetrics,
    Track,
    WorkerState,
)


@dataclass
class OverlayState:
    source_type: str
    mode_name: str
    worker_state: WorkerState
    person_count: int
    detections: list[Detection] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)
    roi: tuple[float, float, float, float] = (0.05, 0.05, 0.95, 0.95)
    virtual_line: tuple[tuple[float, float], tuple[float, float]] = ((0.05, 0.55), (0.95, 0.55))
    access_session: dict | None = None
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class EdgeAIWorker:
    """Non-blocking capture + event-driven inference worker with bounded buffer."""

    def __init__(
        self,
        config: AIConfig,
        *,
        camera: CameraSource | None = None,
        on_event: Callable[[dict], None] | None = None,
        on_metrics: Callable[[RuntimeMetrics], None] | None = None,
        on_session_update: Callable[[dict], None] | None = None,
        evidence_dir: Path | None = None,
    ):
        self.config = config
        self.camera = camera or create_camera_source(config)
        self.on_event = on_event
        self.on_metrics = on_metrics
        self.on_session_update = on_session_update
        self.evidence_dir = evidence_dir
        self.buffer = LatestFrameBuffer(max_size=config.frame_queue_size)

        self.roi: tuple[float, float, float, float] = (0.05, 0.05, 0.95, 0.95)
        self.virtual_line: tuple[tuple[float, float], tuple[float, float]] = ((0.05, 0.55), (0.95, 0.55))

        self.motion_gate = MotionGate()
        self.tracker = ByteStyleTracker(
            high_conf=config.person_confidence,
            roi=self.roi,
            virtual_line=self.virtual_line,
        )
        self.loitering = LoiteringDetector(threshold_seconds=config.loitering_seconds)
        self.tailgating = TailgatingMonitor(min_track_confidence=config.person_confidence)

        self._face_pipe: FacePipeline | None = None
        self._person_det: YOLOXPersonDetector | None = None
        self._model_error: str | None = None

        self._state: WorkerState = "IDLE"
        self._enrolling_until_s = 0.0
        self._auth_until_s = 0.0
        self._alert_until_s = 0.0
        self._last_infer_s = 0.0
        self._last_idle_keyframe_s = 0.0
        self._last_metrics_emit_s = 0.0
        self._latencies: deque[float] = deque(maxlen=30)
        self._infer_times: deque[float] = deque(maxlen=30)
        self._last_frame: CameraFrame | None = None
        self._last_tracks: list[Track] = []
        self._last_dets: list[Detection] = []
        self._last_person_present_emit_s = -1e9
        self._overlay_lock = threading.Lock()
        self._step_lock = threading.RLock()
        self._overlay_jpeg: bytes | None = None
        self._overlay = OverlayState(
            source_type=self.camera.source_type,
            mode_name=self.camera.mode_name,
            worker_state="IDLE",
            person_count=0,
            roi=self.roi,
            virtual_line=self.virtual_line,
        )
        self._proc = psutil.Process(os.getpid())
        self._stop = threading.Event()
        self._cap_thread: threading.Thread | None = None
        self._inf_thread: threading.Thread | None = None

    def configure_geometry(
        self,
        *,
        roi: tuple[float, float, float, float] | None = None,
        virtual_line: tuple[tuple[float, float], tuple[float, float]] | None = None,
    ) -> None:
        if roi is not None:
            self.roi = roi
            self.tracker.roi = roi
        if virtual_line is not None:
            self.virtual_line = virtual_line
            self.tracker.virtual_line = virtual_line

    def _ensure_models(self) -> None:
        if self._model_error:
            return
        try:
            if (self.config.person_detection_enabled or self.config.loitering_enabled or self.config.tailgating_enabled) and self._person_det is None:
                self._person_det = YOLOXPersonDetector(
                    self.config.person_model,
                    runtime=self.config.ai_runtime,
                    conf_threshold=self.config.person_confidence,
                    cpu_threads=self.config.cpu_threads,
                )
                self._person_det.warmup()
            if self.config.face_verification_enabled and self._face_pipe is None:
                self._face_pipe = FacePipeline(
                    self.config.yunet_model,
                    self.config.sface_model,
                )
                self._face_pipe.warmup()
        except (OSError, RuntimeError, ValueError, cv2.error) as exc:
            self._model_error = str(exc)

    def _get_face_pipeline(self) -> FacePipeline:
        if self._face_pipe is None:
            self._face_pipe = FacePipeline(self.config.yunet_model, self.config.sface_model)
            self._face_pipe.warmup()
        return self._face_pipe

    def start(self) -> None:
        if self._inf_thread and self._inf_thread.is_alive():
            return
        self._stop.clear()
        self._ensure_models()
        self.camera.open()
        self._proc.cpu_percent(None)
        self._cap_thread = threading.Thread(target=self._capture_loop, name="ai-capture", daemon=True)
        self._inf_thread = threading.Thread(target=self._inference_loop, name="ai-infer", daemon=True)
        self._cap_thread.start()
        self._inf_thread.start()

    def stop(self) -> None:
        self._stop.set()
        for t in (self._cap_thread, self._inf_thread):
            if t is not None and t.is_alive():
                t.join(timeout=2.5)
        self.camera.close()

    def switch_camera(self, new_camera: CameraSource) -> None:
        was_running = bool(self._inf_thread and self._inf_thread.is_alive())
        if was_running:
            self.stop()
        self.camera = new_camera
        self.buffer.clear()
        self.tracker.reset()
        self.loitering.reset()
        self.motion_gate.reset()
        self._last_frame = None
        if was_running:
            self.start()
        else:
            self.camera.open()

    def activate_access_session(
        self, session_id: str, *, expected_entries: int = 1, window_seconds: float | None = None
    ) -> dict:
        win = window_seconds or self.config.tailgating_window_seconds
        sess = self.tailgating.start_session(
            session_id, expected_entries=expected_entries, now_s=time.monotonic(), window_seconds=win
        )
        return self._session_dict(sess)

    def set_enrolling(self, active: bool, duration_s: float = 30.0) -> None:
        self._enrolling_until_s = time.monotonic() + duration_s if active else 0.0

    def extract_face_from_latest(self) -> FaceSampleResult:
        self.set_enrolling(True, 5.0)
        frame = self._latest_or_read()
        if frame is None:
            return FaceSampleResult(ok=False, reason="CAMERA_OFFLINE")
        try:
            pipe = self._get_face_pipeline()
        except (OSError, RuntimeError, ValueError, cv2.error):
            return FaceSampleResult(ok=False, reason="AI_UNAVAILABLE")
        return pipe.extract(frame.image)

    def verify_face_from_latest(self, templates: list[bytes], *, threshold: float | None = None) -> FaceVerificationResult:
        self._auth_until_s = time.monotonic() + 2.0
        frame = self._latest_or_read()
        if frame is None:
            return FaceVerificationResult(matched=False, reason="CAMERA_OFFLINE", threshold=threshold or self.config.face_threshold)
        try:
            pipe = self._get_face_pipeline()
        except (OSError, RuntimeError, ValueError, cv2.error):
            return FaceVerificationResult(matched=False, reason="AI_UNAVAILABLE", threshold=threshold or self.config.face_threshold)
        return pipe.verify(frame.image, templates, threshold=threshold or self.config.face_threshold)

    def _latest_or_read(self) -> CameraFrame | None:
        frame = self.buffer.peek_latest() or self._last_frame
        if frame is None and self.camera.open():
            frame = self.camera.read()
            if frame is not None:
                self._last_frame = frame
        return frame

    def step_once(self, *, force_infer: bool = False) -> RuntimeMetrics:
        """Process one capture/inference cycle synchronously (used by loop, tests, and benchmarks)."""
        with self._step_lock:
            return self._step_once_locked(force_infer=force_infer)

    def _step_once_locked(self, *, force_infer: bool = False) -> RuntimeMetrics:
        frame = self.buffer.pop_latest()
        if frame is None:
            frame = self.camera.read()
        if frame is not None:
            self._last_frame = frame

        now_s = time.monotonic()
        cam_health = self.camera.health()
        if not cam_health.online or self._last_frame is None:
            self._state = "CAMERA_OFFLINE"
            self.tailgating.mark_camera_offline()
            metrics = self._snapshot_metrics(0.0)
            self._render_overlay(None, [], [])
            return metrics

        if self._model_error:
            self._state = "DEGRADED"
            return self._snapshot_metrics(0.0)

        # Synthetic source processes scripted scenario specs deterministically
        if isinstance(self.camera, SyntheticEventSource):
            self._process_synthetic(now_s)
            metrics = self._snapshot_metrics(0.0)
            self._render_overlay(self._last_frame, self._last_dets, self._last_tracks)
            return metrics

        target_fps = self._target_fps(now_s)
        min_interval = 1.0 / max(0.5, target_fps)
        if not force_infer and (now_s - self._last_infer_s) < min_interval:
            self._render_overlay(self._last_frame, self._last_dets, self._last_tracks)
            return self._snapshot_metrics(0.0)

        # Motion gating in IDLE mode still lets periodic keyframes run so stationary people are detected
        motion_ok, _ = self.motion_gate.has_motion(self._last_frame.image, self.roi)
        keyframe_due = (now_s - self._last_idle_keyframe_s) >= max(1.0, 2.0 / max(0.5, self.config.idle_fps))
        if (
            not force_infer
            and self._state == "IDLE"
            and not motion_ok
            and not keyframe_due
            and not (self.tailgating.session and self.tailgating.session.status == "ACTIVE")
        ):
            self._render_overlay(self._last_frame, self._last_dets, self._last_tracks)
            return self._snapshot_metrics(0.0)

        self._last_infer_s = now_s
        if self._state == "IDLE":
            self._last_idle_keyframe_s = now_s

        dets: list[Detection] = []
        lat_ms = 0.0
        if self._person_det is not None and (
            self.config.person_detection_enabled or self.config.loitering_enabled or self.config.tailgating_enabled
        ):
            dets, lat_ms = self._person_det.detect(self._last_frame.image, roi=None)

        h, w = self._last_frame.image.shape[:2]
        tracks, crossings = self.tracker.update(dets, frame_width=w, frame_height=h, now_s=now_s)
        self._last_dets = dets
        self._last_tracks = tracks
        self._latencies.append(lat_ms)
        self._infer_times.append(now_s)

        in_roi_tracks = [t for t in tracks if t.in_roi]
        if in_roi_tracks and now_s - self._last_person_present_emit_s >= 5.0:
            self._last_person_present_emit_s = now_s
            self._emit(
                "PERSON_DETECTED",
                "INFO",
                track_id=in_roi_tracks[0].track_id,
                person_count=len(in_roi_tracks),
                confidence=in_roi_tracks[0].bbox.confidence,
            )

        for cross in crossings:
            self._emit(
                cross.kind,
                "INFO",
                track_id=cross.track_id,
                person_count=len(in_roi_tracks),
                confidence=cross.confidence,
            )

        sess_active = bool(self.tailgating.session and self.tailgating.session.status == "ACTIVE")
        if self.config.tailgating_enabled and self.tailgating.session is not None:
            sess, tg_now = self.tailgating.update(crossings, now_s=now_s)
            if sess is not None and self.on_session_update:
                self.on_session_update(self._session_dict(sess))
            if tg_now and sess is not None:
                self._alert_until_s = now_s + 10.0
                ev_path = self._save_evidence(self._last_frame.image, f"tailgating-{sess.session_id}")
                self._emit(
                    "TAILGATING_SUSPECTED",
                    "ALERT",
                    session_id=sess.session_id,
                    person_count=sess.actual_entries,
                    confidence=max((c.confidence for c in crossings), default=0.8),
                    evidence_path=ev_path,
                    meta={"expected": sess.expected_entries, "actual": sess.actual_entries},
                )

        if self.config.loitering_enabled:
            for alert in self.loitering.evaluate(tracks, now_s=now_s, access_session_active=sess_active):
                self._alert_until_s = now_s + 10.0
                ev_path = self._save_evidence(self._last_frame.image, f"loitering-t{alert.track_id}")
                self._emit(
                    "LOITERING_SUSPECTED",
                    "WARN",
                    track_id=alert.track_id,
                    person_count=len(in_roi_tracks),
                    dwell_seconds=alert.dwell_seconds,
                    confidence=alert.confidence,
                    evidence_path=ev_path,
                )

        self._update_state(now_s, bool(in_roi_tracks), sess_active)
        self._render_overlay(self._last_frame, dets, tracks)
        metrics = self._snapshot_metrics(lat_ms)
        if self.on_metrics and (now_s - self._last_metrics_emit_s >= 2.0):
            self._last_metrics_emit_s = now_s
            self.on_metrics(metrics)
        return metrics

    def _process_synthetic(self, now_s: float) -> None:
        assert isinstance(self.camera, SyntheticEventSource)
        while True:
            spec = self.camera.pop_event()
            if spec is None:
                break
            if spec.kind in {"PERSON_ENTERED", "PERSON_EXITED"} and self.tailgating.session:
                from tcp_lock_ai.tracking.tracker import CrossingEvent

                ev = CrossingEvent(
                    kind=spec.kind,  # type: ignore[arg-type]
                    track_id=spec.track_id or 1,
                    confidence=spec.confidence,
                    timestamp=now_s,
                )
                sess, tg_now = self.tailgating.update([ev], now_s=now_s)
                if sess and self.on_session_update:
                    self.on_session_update(self._session_dict(sess))
                if tg_now and sess:
                    self._emit(
                        "TAILGATING_SUSPECTED",
                        "ALERT",
                        session_id=sess.session_id,
                        person_count=sess.actual_entries,
                        confidence=spec.confidence,
                        meta={"expected": sess.expected_entries, "actual": sess.actual_entries, "synthetic": True},
                    )
            severity = "ALERT" if spec.kind == "TAILGATING_SUSPECTED" else "WARN" if "LOITERING" in spec.kind or "DISCONNECTED" in spec.kind else "INFO"
            self._emit(
                spec.kind,
                severity,
                event_id=spec.event_id,
                track_id=spec.track_id,
                person_count=spec.person_count,
                dwell_seconds=spec.dwell_seconds,
                confidence=spec.confidence,
                meta={**spec.meta, "synthetic": True},
            )

    def _capture_loop(self) -> None:
        while not self._stop.is_set():
            frame = self.camera.read()
            if frame is not None:
                self.buffer.push(frame)
            interval = 1.0 / max(1.0, (10.0 * self.camera.health().speed))
            self._stop.wait(interval)

    def _inference_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.step_once()
            except (OSError, RuntimeError, ValueError, cv2.error) as exc:
                self._model_error = str(exc)
                self._state = "DEGRADED"
            self._stop.wait(0.05)

    def _target_fps(self, now_s: float) -> float:
        if self._enrolling_until_s > now_s or self._auth_until_s > now_s:
            return self.config.active_fps
        if self.tailgating.session and self.tailgating.session.status == "ACTIVE":
            return self.config.active_fps
        if self._state in {"PERSON_PRESENT", "ALERT_ACTIVE"}:
            return self.config.active_fps
        return self.config.idle_fps

    def _update_state(self, now_s: float, person_present: bool, sess_active: bool) -> None:
        if now_s < self._enrolling_until_s:
            self._state = "ENROLLING"
        elif now_s < self._auth_until_s:
            self._state = "AUTHENTICATING"
        elif sess_active:
            self._state = "ACCESS_ACTIVE"
        elif now_s < self._alert_until_s:
            self._state = "ALERT_ACTIVE"
        elif person_present:
            self._state = "PERSON_PRESENT"
        else:
            self._state = "IDLE"

    def _emit(
        self,
        kind: str,
        severity: str,
        *,
        event_id: str | None = None,
        session_id: str | None = None,
        track_id: int | None = None,
        person_count: int | None = None,
        dwell_seconds: float | None = None,
        confidence: float | None = None,
        evidence_path: str | None = None,
        meta: dict | None = None,
    ) -> None:
        if not self.on_event:
            return
        self.on_event(
            {
                "event_id": event_id or str(uuid4()),
                "camera_id": self.camera.camera_id,
                "kind": kind,
                "severity": severity,
                "source_type": self.camera.source_type,
                "session_id": session_id,
                "track_id": track_id,
                "person_count": person_count,
                "dwell_seconds": dwell_seconds,
                "confidence": confidence,
                "evidence_path": evidence_path,
                "meta": meta or {},
                "occurred_at": datetime.now(UTC),
            }
        )

    def _save_evidence(self, image: np.ndarray, prefix: str) -> str | None:
        if not self.config.evidence_enabled or self.evidence_dir is None:
            return None
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        fname = f"{prefix}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.jpg"
        out_path = self.evidence_dir / fname
        cv2.imwrite(str(out_path), image, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return fname

    def _render_overlay(
        self, frame: CameraFrame | None, detections: list[Detection], tracks: list[Track]
    ) -> None:
        cam_health = self.camera.health()
        sess_dict = self._session_dict(self.tailgating.session) if self.tailgating.session else None
        if frame is not None:
            canvas = frame.image.copy()
            h, w = canvas.shape[:2]
            rx1, ry1, rx2, ry2 = self.roi
            cv2.rectangle(canvas, (int(rx1 * w), int(ry1 * h)), (int(rx2 * w), int(ry2 * h)), (245, 166, 35), 2)
            (lx1, ly1), (lx2, ly2) = self.virtual_line
            cv2.line(canvas, (int(lx1 * w), int(ly1 * h)), (int(lx2 * w), int(ly2 * h)), (0, 220, 255), 2)
            for t in tracks:
                b = t.bbox
                color = (40, 210, 90) if t.state == "CONFIRMED" else (180, 180, 60)
                cv2.rectangle(canvas, (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2)), color, 2)
                cv2.putText(
                    canvas,
                    f"#{t.track_id} {b.confidence:.2f}",
                    (int(b.x1), max(14, int(b.y1) - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    color,
                    2,
                )
            badge = f"{frame.source_type} | {self._state} | P:{len([t for t in tracks if t.in_roi])}"
            cv2.putText(canvas, badge, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2)
            ok, encoded = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            jpeg_bytes = encoded.tobytes() if ok else None
        else:
            jpeg_bytes = None

        with self._overlay_lock:
            if jpeg_bytes is not None:
                self._overlay_jpeg = jpeg_bytes
            self._overlay = OverlayState(
                source_type=cam_health.source_type,
                mode_name=cam_health.mode,
                worker_state=self._state,
                person_count=len([t for t in tracks if t.in_roi]),
                detections=list(detections),
                tracks=list(tracks),
                roi=self.roi,
                virtual_line=self.virtual_line,
                access_session=sess_dict,
            )

    def get_overlay_jpeg(self) -> bytes | None:
        with self._overlay_lock:
            return self._overlay_jpeg

    def get_status(self) -> dict:
        cam = self.camera.health()
        metrics = self._snapshot_metrics(self._latencies[-1] if self._latencies else 0.0)
        with self._overlay_lock:
            ov = self._overlay
        return {
            "camera": {
                "cameraId": cam.camera_id,
                "mode": cam.mode,
                "sourceType": cam.source_type,
                "online": cam.online,
                "paused": cam.paused,
                "speed": cam.speed,
                "frameIndex": cam.frame_index,
                "totalFrames": cam.total_frames,
                "captureFps": cam.capture_fps,
                "bandwidthKbps": cam.bandwidth_kbps,
                "lastFrameAt": cam.last_frame_at,
                "lastError": cam.last_error,
            },
            "workerState": ov.worker_state,
            "modelError": self._model_error,
            "runtimeName": metrics.runtime_name,
            "personCount": ov.person_count,
            "roi": list(ov.roi),
            "virtualLine": [list(ov.virtual_line[0]), list(ov.virtual_line[1])],
            "tracks": [
                {
                    "trackId": t.track_id,
                    "state": t.state,
                    "direction": t.direction,
                    "inRoi": t.in_roi,
                    "dwellSeconds": round(t.dwell_seconds, 1),
                    "confidence": t.bbox.confidence,
                    "bbox": [round(t.bbox.x1, 1), round(t.bbox.y1, 1), round(t.bbox.x2, 1), round(t.bbox.y2, 1)],
                }
                for t in ov.tracks
            ],
            "accessSession": ov.access_session,
            "metrics": {
                "cpuPercent": metrics.cpu_percent,
                "ramMb": metrics.ram_mb,
                "captureFps": metrics.capture_fps,
                "inferenceFps": metrics.inference_fps,
                "latencyMs": metrics.latency_ms,
                "droppedFrames": metrics.dropped_frames,
                "queueSize": metrics.queue_size,
                "bandwidthKbps": metrics.bandwidth_kbps,
            },
        }

    def _snapshot_metrics(self, latest_lat_ms: float) -> RuntimeMetrics:
        cam = self.camera.health()
        inf_fps = 0.0
        if len(self._infer_times) >= 2:
            span = self._infer_times[-1] - self._infer_times[0]
            if span > 0:
                inf_fps = round((len(self._infer_times) - 1) / span, 2)
        avg_lat = round(sum(self._latencies) / len(self._latencies), 2) if self._latencies else latest_lat_ms
        return RuntimeMetrics(
            worker_state=self._state,
            source_type=cam.source_type,
            runtime_name=self._person_det.name if self._person_det else "idle-no-detector",
            cpu_percent=round(self._proc.cpu_percent(None), 1),
            ram_mb=round(self._proc.memory_info().rss / (1024 * 1024), 1),
            capture_fps=cam.capture_fps,
            inference_fps=inf_fps,
            latency_ms=avg_lat,
            dropped_frames=self.buffer.dropped_frames,
            queue_size=self.buffer.size(),
            recorded_at=datetime.now(UTC),
            bandwidth_kbps=cam.bandwidth_kbps,
        )

    @staticmethod
    def _session_dict(sess) -> dict:
        return {
            "sessionId": sess.session_id,
            "expectedEntries": sess.expected_entries,
            "actualEntries": sess.actual_entries,
            "actualExits": sess.actual_exits,
            "status": sess.status,
            "startedAtS": round(sess.started_at_s, 2),
            "expiresAtS": round(sess.expires_at_s, 2),
        }

    @classmethod
    def health_check_preview(cls) -> CameraHealth | None:
        return None
