"""Coordinator bridging EdgeAIWorker, PostgreSQL AI models, Face Verification, and Policy/Risk Engine."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from os import environ
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.engines.policy import RISK_WEIGHTS
from app.models.ai import (
    AccessSession,
    AIConfiguration,
    AIEvent,
    Camera,
    FaceTemplate,
    FaceVerificationAttempt,
    InferenceMetric,
)
from app.models.schema import AuditLog, Door
from app.services.policy import PolicyService, evidence

logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[3]
EVIDENCE_DIR = REPO_ROOT / "output" / "ai-evidence"


class AIManager:
    """Lazy-initialized Edge AI coordinator. Zero AI imports/load when ai_enabled=False."""

    def __init__(self, notify):
        self.notify = notify
        self._lock = threading.RLock()
        self._worker = None
        self._door_id: str | None = None
        self._camera_id: str = "CAM-001"
        self._last_metric_saved_s = 0.0
        self._env_enabled = environ.get("AI_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}

    def ensure_door_records(self, db: Session, door_id: str) -> tuple[Camera, AIConfiguration]:
        now = datetime.now(UTC)
        cam = db.scalar(select(Camera).where(Camera.door_id == door_id))
        if cam is None:
            cam_id = "CAM-001" if db.get(Camera, "CAM-001") is None else f"CAM-{door_id}"
            cam = Camera(
                id=cam_id,
                door_id=door_id,
                name=f"Camera {door_id}",
                source_mode=environ.get("CAMERA_SOURCE", "video_file").strip().lower(),
                source_uri=environ.get("VIDEO_FILE", "vtest.avi"),
                roi=[0.05, 0.05, 0.95, 0.95],
                virtual_line=[[0.05, 0.55], [0.95, 0.55]],
            )
            db.add(cam)
            db.flush()

        cfg = db.get(AIConfiguration, door_id)
        if cfg is None:
            cfg = AIConfiguration(
                door_id=door_id,
                ai_enabled=self._env_enabled,
                face_verification_mode="FINGERPRINT_AND_FACE"
                if environ.get("FACE_VERIFICATION_ENABLED", "").strip().lower() in {"1", "true"}
                else "FINGERPRINT_ONLY",
                idle_fps=float(environ.get("AI_IDLE_FPS", "2.0")),
                active_fps=float(environ.get("AI_ACTIVE_FPS", "10.0")),
                evidence_enabled=environ.get("AI_EVIDENCE_ENABLED", "").strip().lower() in {"1", "true"},
                updated_at=now,
            )
            db.add(cfg)
            db.flush()
        return cam, cfg

    def startup(self, default_door_id: str) -> None:
        if not self._env_enabled:
            # Check DB flag safely only if table exists; if not enabled, remain dormant
            try:
                with Session(engine()) as db, db.begin():
                    if db.get(Door, default_door_id) is None:
                        return
                    cfg = db.get(AIConfiguration, default_door_id)
                    if not cfg or not cfg.ai_enabled:
                        return
                    self.start_worker(db, default_door_id)
            except SQLAlchemyError:
                return
            return
        with Session(engine()) as db, db.begin():
            if db.get(Door, default_door_id) is None:
                return
            self.ensure_door_records(db, default_door_id)
            self.start_worker(db, default_door_id)

    def stop(self) -> None:
        with self._lock:
            if self._worker is not None:
                self._worker.stop()
                self._worker = None

    def start_worker(self, db: Session, door_id: str) -> None:
        from tcp_lock_ai.camera import create_camera_source
        from tcp_lock_ai.config import ASSETS_DIR, AIConfig
        from tcp_lock_ai.pipeline import EdgeAIWorker

        cam, cfg = self.ensure_door_records(db, door_id)
        ai_cfg = self._build_ai_config(cam, cfg, ASSETS_DIR, AIConfig)
        with self._lock:
            if self._worker is not None:
                self._worker.stop()
            self._door_id = door_id
            self._camera_id = cam.id
            camera = create_camera_source(ai_cfg, camera_id=cam.id)
            worker = EdgeAIWorker(
                ai_cfg,
                camera=camera,
                on_event=self._handle_ai_event,
                on_metrics=self._handle_metrics,
                on_session_update=self._handle_session_update,
                evidence_dir=EVIDENCE_DIR,
            )
            worker.configure_geometry(
                roi=(float(cam.roi[0]), float(cam.roi[1]), float(cam.roi[2]), float(cam.roi[3])),
                virtual_line=(
                    (float(cam.virtual_line[0][0]), float(cam.virtual_line[0][1])),
                    (float(cam.virtual_line[1][0]), float(cam.virtual_line[1][1])),
                ),
            )
            worker.start()
            self._worker = worker

    @staticmethod
    def _build_ai_config(cam: Camera, cfg: AIConfiguration, assets_dir: Path, config_cls):
        video_path = assets_dir / "videos" / "vtest.avi"
        if cam.source_mode == "video_file" and cam.source_uri:
            candidate = Path(cam.source_uri)
            if not candidate.is_absolute():
                candidate = assets_dir / "videos" / candidate.name
            if candidate.exists():
                video_path = candidate

        img_dir = assets_dir / "images"
        if cam.source_mode == "image_sequence" and cam.source_uri:
            cand_dir = Path(cam.source_uri)
            if not cand_dir.is_absolute():
                cand_dir = assets_dir / cand_dir.name
            if cand_dir.exists():
                img_dir = cand_dir

        return config_cls(
            ai_enabled=cfg.ai_enabled,
            camera_source=cam.source_mode,
            camera_url=cam.source_uri if cam.source_mode in {"esp32_cam", "webcam"} else "",
            video_file=str(video_path),
            image_sequence_dir=str(img_dir),
            face_verification_enabled=cfg.face_verification_mode != "FINGERPRINT_ONLY" or cfg.ai_enabled,
            person_detection_enabled=cfg.ai_enabled,
            loitering_enabled=cfg.ai_enabled,
            tailgating_enabled=cfg.ai_enabled,
            idle_fps=cfg.idle_fps,
            active_fps=cfg.active_fps,
            face_threshold=cfg.face_threshold,
            person_confidence=cfg.person_confidence,
            loitering_seconds=cfg.loitering_seconds,
            tailgating_window_seconds=cfg.tailgating_window_seconds,
            evidence_enabled=cfg.evidence_enabled,
        )

    def sync_config(self, db: Session, door_id: str) -> None:
        cam, cfg = self.ensure_door_records(db, door_id)
        if not cfg.ai_enabled:
            self.stop()
            cam.online = False
            cam.health_status = "DISABLED"
            return
        self.start_worker(db, door_id)

    def get_worker(self):
        with self._lock:
            return self._worker

    def verify_for_access(
        self, db: Session, user_id: UUID, door_id: str, event_id: UUID, mode: str, threshold: float
    ) -> tuple[bool, str]:
        now = datetime.now(UTC)
        templates = list(
            db.scalars(
                select(FaceTemplate.embedding)
                .where(FaceTemplate.door_id == door_id, FaceTemplate.user_id == user_id)
                .order_by(FaceTemplate.sample_index)
            )
        )
        if not templates:
            self._save_verify_attempt(db, event_id, door_id, user_id, mode, "FACE_NOT_ENROLLED", None, threshold, 0.0, "VIDEO_SIMULATION", now)
            return False, "FACE_NOT_ENROLLED"

        worker = self.get_worker()
        if worker is None:
            self._save_verify_attempt(db, event_id, door_id, user_id, mode, "AI_UNAVAILABLE", None, threshold, 0.0, "VIDEO_SIMULATION", now)
            return False, "AI_UNAVAILABLE"

        res = worker.verify_face_from_latest(templates, threshold=threshold)
        cam_source = worker.camera.source_type
        self._save_verify_attempt(
            db,
            event_id,
            door_id,
            user_id,
            mode,
            res.reason,
            res.similarity,
            threshold,
            res.latency_ms,
            cam_source,
            now,
        )
        db.add(
            AIEvent(
                id=uuid4(),
                door_id=door_id,
                camera_id=self._camera_id,
                kind=res.reason if res.reason in {"FACE_MATCHED", "FACE_MISMATCHED"} else "FACE_MISMATCHED",
                severity="INFO" if res.matched else "WARN",
                source_type=cam_source,
                confidence=res.similarity,
                meta={"mode": mode, "result": res.reason, "userId": str(user_id)},
                occurred_at=now,
            )
        )
        return res.matched, res.reason

    @staticmethod
    def _save_verify_attempt(
        db: Session,
        event_id: UUID,
        door_id: str,
        user_id: UUID,
        mode: str,
        result: str,
        similarity: float | None,
        threshold: float,
        latency_ms: float,
        source_type: str,
        now: datetime,
    ) -> None:
        existing = db.scalar(
            select(FaceVerificationAttempt).where(FaceVerificationAttempt.access_request_id == event_id)
        )
        if existing is not None:
            return
        db.add(
            FaceVerificationAttempt(
                id=uuid4(),
                access_request_id=event_id,
                door_id=door_id,
                user_id=user_id,
                mode=mode,
                result=result,
                similarity=similarity,
                threshold=threshold,
                latency_ms=latency_ms,
                source_type=source_type,
                created_at=now,
            )
        )

    def create_access_session_in_db(
        self, db: Session, door_id: str, event_id: UUID | None, trigger_kind: str, expected_entries: int = 1
    ) -> tuple[str, int, float] | None:
        cfg = db.get(AIConfiguration, door_id)
        if not cfg or not cfg.ai_enabled:
            return None
        now = datetime.now(UTC)
        win_s = cfg.tailgating_window_seconds
        sess = AccessSession(
            id=uuid4(),
            door_id=door_id,
            access_event_id=event_id,
            trigger_kind=trigger_kind,
            expected_entries=expected_entries,
            status="ACTIVE",
            started_at=now,
            expires_at=now + timedelta(seconds=win_s),
        )
        db.add(sess)
        db.flush()
        return str(sess.id), expected_entries, win_s

    def activate_worker_session(self, session_info: tuple[str, int, float] | None) -> None:
        if session_info is None:
            return
        sid, expected_entries, win_s = session_info
        worker = self.get_worker()
        if worker is not None:
            worker.activate_access_session(sid, expected_entries=expected_entries, window_seconds=win_s)

    def on_access_granted(
        self, door_id: str, event_id: UUID | None, trigger_kind: str, expected_entries: int = 1
    ) -> None:
        with Session(engine()) as db, db.begin():
            info = self.create_access_session_in_db(db, door_id, event_id, trigger_kind, expected_entries)
        if info is not None:
            self.activate_worker_session(info)
            self.notify()

    def _handle_ai_event(self, payload: dict) -> None:
        door_id = self._door_id
        if not door_id:
            return
        ev_id = UUID(payload["event_id"])
        occurred = payload["occurred_at"]
        kind = payload["kind"]
        session_id = UUID(payload["session_id"]) if payload.get("session_id") else None
        try:
            with Session(engine()) as db, db.begin():
                if db.get(AIEvent, ev_id) is not None:
                    return
                if db.get(Camera, payload["camera_id"]) is None:
                    return
                db.add(
                    AIEvent(
                        id=ev_id,
                        door_id=door_id,
                        camera_id=payload["camera_id"],
                        session_id=session_id,
                        kind=kind,
                        severity=payload["severity"],
                        source_type=payload["source_type"],
                        track_id=payload.get("track_id"),
                        person_count=payload.get("person_count"),
                        dwell_seconds=payload.get("dwell_seconds"),
                        confidence=payload.get("confidence"),
                        evidence_path=payload.get("evidence_path"),
                        meta=payload.get("meta") or {},
                        occurred_at=occurred,
                    )
                )
                if kind in {"LOITERING_SUSPECTED", "TAILGATING_SUSPECTED", "CAMERA_OFFLINE"}:
                    policy = PolicyService(db)
                    security = policy.lock(door_id)
                    weight = RISK_WEIGHTS.get(kind, 2)
                    policy.alert(door_id, kind, occurred, [evidence(ev_id, kind, occurred, weight)])
                    if kind in RISK_WEIGHTS and security.mode != "LOCKDOWN":
                        policy.evaluate_risk(security, occurred)
                    db.add(AuditLog(action=f"AI_{kind}", target=f"{door_id}/{ev_id}", at=occurred))
                db.flush()
            self.notify()
        except SQLAlchemyError:
            logger.exception("Failed persisting AI event %s", kind)

    def _handle_session_update(self, sess_dict: dict) -> None:
        try:
            sid = UUID(sess_dict["sessionId"])
            with Session(engine()) as db, db.begin():
                row = db.get(AccessSession, sid)
                if row is None:
                    return
                row.actual_entries = int(sess_dict["actualEntries"])
                row.actual_exits = int(sess_dict["actualExits"])
                row.status = sess_dict["status"]
                if row.status in {"COMPLETED", "CLOSED", "INCONCLUSIVE"} and row.closed_at is None:
                    row.closed_at = datetime.now(UTC)
        except (SQLAlchemyError, ValueError):
            logger.exception("Failed updating access session projection")

    def _handle_metrics(self, metrics) -> None:
        door_id = self._door_id
        if not door_id:
            return
        try:
            with Session(engine()) as db, db.begin():
                cam = db.get(Camera, self._camera_id)
                if cam is None:
                    return
                cam.online = metrics.worker_state != "CAMERA_OFFLINE"
                cam.capture_fps = metrics.capture_fps
                cam.inference_fps = metrics.inference_fps
                cam.health_status = metrics.worker_state
                cam.last_frame_at = metrics.recorded_at
                db.add(
                    InferenceMetric(
                        id=uuid4(),
                        camera_id=cam.id,
                        worker_state=metrics.worker_state,
                        runtime_name=metrics.runtime_name,
                        cpu_percent=metrics.cpu_percent,
                        ram_mb=metrics.ram_mb,
                        capture_fps=metrics.capture_fps,
                        inference_fps=metrics.inference_fps,
                        latency_ms=metrics.latency_ms,
                        dropped_frames=metrics.dropped_frames,
                        queue_size=metrics.queue_size,
                        bandwidth_kbps=metrics.bandwidth_kbps,
                        recorded_at=metrics.recorded_at,
                    )
                )
                # Keep newest 200 metrics per camera
                old_ids = list(
                    db.scalars(
                        select(InferenceMetric.id)
                        .where(InferenceMetric.camera_id == cam.id)
                        .order_by(InferenceMetric.recorded_at.desc())
                        .offset(200)
                    )
                )
                if old_ids:
                    db.execute(delete(InferenceMetric).where(InferenceMetric.id.in_(old_ids)))
        except SQLAlchemyError:
            logger.exception("Failed persisting inference metrics")

    def face_counts_by_user(self, db: Session, door_id: str) -> dict[UUID, dict]:
        rows = db.execute(
            select(
                FaceTemplate.user_id,
                func.count(FaceTemplate.id),
                func.avg(FaceTemplate.quality_score),
                func.max(FaceTemplate.created_at),
            )
            .where(FaceTemplate.door_id == door_id)
            .group_by(FaceTemplate.user_id)
        ).all()
        return {
            uid: {
                "userId": uid,
                "doorId": door_id,
                "sampleCount": int(cnt),
                "avgQuality": round(float(qual or 0.0), 3),
                "updatedAt": updated,
            }
            for uid, cnt, qual, updated in rows
        }
