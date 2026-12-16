"""FastAPI routes for AIoT monitoring, Face Enrollment/Verification, Simulation control, and Metrics."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import delete, select

from app.api.access import DEFAULT_DOOR, find_active_door, find_person, record
from app.api.auth import CurrentAdmin, Db
from app.models.ai import (
    AccessSession,
    AIEvent,
    FaceEnrollmentSession,
    FaceTemplate,
    FaceVerificationAttempt,
    InferenceMetric,
)
from app.services.ai_manager import EVIDENCE_DIR

router = APIRouter(prefix="/ai", tags=["ai"])

SAMPLE_IMAGE_KEYS = {"lena.jpg", "messi5.jpg", "sface_demo_left"}
SAMPLE_VIDEOS = {"vtest.avi"}


class AIConfigUpdate(BaseModel):
    ai_enabled: StrictBool | None = Field(default=None, alias="aiEnabled")
    face_verification_mode: Literal[
        "FINGERPRINT_ONLY", "FINGERPRINT_AND_FACE", "ADAPTIVE_FACE_REQUIRED"
    ] | None = Field(default=None, alias="faceVerificationMode")
    face_threshold: float | None = Field(default=None, ge=0.15, le=0.90, alias="faceThreshold")
    person_confidence: float | None = Field(default=None, ge=0.20, le=0.95, alias="personConfidence")
    loitering_seconds: float | None = Field(default=None, ge=2.0, le=300.0, alias="loiteringSeconds")
    tailgating_window_seconds: float | None = Field(
        default=None, ge=3.0, le=120.0, alias="tailgatingWindowSeconds"
    )
    idle_fps: float | None = Field(default=None, ge=0.5, le=15.0, alias="idleFps")
    active_fps: float | None = Field(default=None, ge=1.0, le=30.0, alias="activeFps")
    evidence_enabled: StrictBool | None = Field(default=None, alias="evidenceEnabled")
    source_mode: Literal[
        "video_file", "image_sequence", "synthetic_events", "webcam", "esp32_cam"
    ] | None = Field(default=None, alias="sourceMode")
    source_uri: str | None = Field(default=None, max_length=255, alias="sourceUri")
    roi: list[float] | None = None
    virtual_line: list[list[float]] | None = Field(default=None, alias="virtualLine")


class SimControlInput(BaseModel):
    action: Literal[
        "pause",
        "resume",
        "reset",
        "set_speed",
        "synthetic_event",
        "disconnect_camera",
        "reconnect_camera",
        "trigger_access_session",
    ]
    speed: float | None = Field(default=None, ge=0.25, le=8.0)
    event_kind: str | None = Field(default=None, alias="eventKind", max_length=40)
    track_id: int | None = Field(default=None, alias="trackId")
    person_count: int | None = Field(default=None, alias="personCount")
    dwell_seconds: float | None = Field(default=None, alias="dwellSeconds")
    expected_entries: int = Field(default=1, ge=1, le=5, alias="expectedEntries")


class FaceEnrollInput(BaseModel):
    user_id: UUID = Field(alias="userId")
    sample_key: Literal["lena.jpg", "messi5.jpg", "sface_demo_left"] | None = Field(
        default=None, alias="sampleKey"
    )
    from_camera: StrictBool = Field(default=False, alias="fromCamera")
    sample_index: int = Field(default=1, ge=1, le=5, alias="sampleIndex")


class FaceVerifyInput(BaseModel):
    user_id: UUID = Field(alias="userId")
    sample_key: Literal["lena.jpg", "messi5.jpg", "sface_demo_left"] | None = Field(
        default=None, alias="sampleKey"
    )
    from_camera: StrictBool = Field(default=False, alias="fromCamera")


def _load_sample_bgr(sample_key: str):
    import cv2
    from tcp_lock_ai.config import ASSETS_DIR

    if sample_key == "sface_demo_left":
        img = cv2.imread(str(ASSETS_DIR / "images" / "sface_demo.jpg"))
        return img[:, : img.shape[1] // 2] if img is not None else None
    if sample_key in {"lena.jpg", "messi5.jpg"}:
        return cv2.imread(str(ASSETS_DIR / "images" / sample_key))
    return None


@router.get("/status")
def ai_status(request: Request, db: Db, _admin: CurrentAdmin, door_id: str = DEFAULT_DOOR):
    find_active_door(db, door_id)
    ai = request.app.state.ai
    cam, cfg = ai.ensure_door_records(db, door_id)
    db.commit()
    worker = ai.get_worker()
    live = worker.get_status() if worker is not None else None
    latest_metric = db.scalar(
        select(InferenceMetric)
        .where(InferenceMetric.camera_id == cam.id)
        .order_by(InferenceMetric.recorded_at.desc())
        .limit(1)
    )
    events = db.scalars(
        select(AIEvent).where(AIEvent.door_id == door_id).order_by(AIEvent.occurred_at.desc()).limit(30)
    )
    enrollments = db.scalars(
        select(FaceEnrollmentSession)
        .where(FaceEnrollmentSession.door_id == door_id)
        .order_by(FaceEnrollmentSession.created_at.desc())
        .limit(20)
    )
    verifications = db.scalars(
        select(FaceVerificationAttempt)
        .where(FaceVerificationAttempt.door_id == door_id)
        .order_by(FaceVerificationAttempt.created_at.desc())
        .limit(20)
    )
    latest_session = db.scalar(
        select(AccessSession)
        .where(AccessSession.door_id == door_id)
        .order_by(AccessSession.started_at.desc())
        .limit(1)
    )
    return {
        "doorId": door_id,
        "config": {
            "aiEnabled": cfg.ai_enabled,
            "faceVerificationMode": cfg.face_verification_mode,
            "faceThreshold": cfg.face_threshold,
            "personConfidence": cfg.person_confidence,
            "loiteringSeconds": cfg.loitering_seconds,
            "tailgatingWindowSeconds": cfg.tailgating_window_seconds,
            "idleFps": cfg.idle_fps,
            "activeFps": cfg.active_fps,
            "evidenceEnabled": cfg.evidence_enabled,
        },
        "camera": {
            "cameraId": cam.id,
            "name": cam.name,
            "mode": cam.source_mode,
            "sourceType": live["camera"]["sourceType"]
            if live
            else ("SYNTHETIC_SIMULATION" if cam.source_mode == "synthetic_events" else "LIVE_CAMERA" if cam.source_mode in {"webcam", "esp32_cam"} else "VIDEO_SIMULATION"),
            "online": live["camera"]["online"] if live else cam.online,
            "paused": live["camera"]["paused"] if live else False,
            "speed": live["camera"]["speed"] if live else 1.0,
            "captureFps": live["camera"]["captureFps"] if live else cam.capture_fps,
            "bandwidthKbps": live["camera"]["bandwidthKbps"] if live else None,
            "lastFrameAt": live["camera"]["lastFrameAt"] if live else cam.last_frame_at,
            "lastError": live["camera"]["lastError"] if live else cam.last_error,
            "roi": live["roi"] if live else cam.roi,
            "virtualLine": live["virtualLine"] if live else cam.virtual_line,
        },
        "workerState": live["workerState"] if live else ("DISABLED" if not cfg.ai_enabled else "STARTING"),
        "runtimeName": live["runtimeName"] if live else (latest_metric.runtime_name if latest_metric else "disabled"),
        "personCount": live["personCount"] if live else 0,
        "tracks": live["tracks"] if live else [],
        "accessSession": live["accessSession"]
        if live and live["accessSession"]
        else (
            {
                "sessionId": str(latest_session.id),
                "triggerKind": latest_session.trigger_kind,
                "expectedEntries": latest_session.expected_entries,
                "actualEntries": latest_session.actual_entries,
                "actualExits": latest_session.actual_exits,
                "status": latest_session.status,
            }
            if latest_session
            else None
        ),
        "metrics": live["metrics"]
        if live
        else (
            {
                "cpuPercent": latest_metric.cpu_percent,
                "ramMb": latest_metric.ram_mb,
                "captureFps": latest_metric.capture_fps,
                "inferenceFps": latest_metric.inference_fps,
                "latencyMs": latest_metric.latency_ms,
                "droppedFrames": latest_metric.dropped_frames,
                "queueSize": latest_metric.queue_size,
                "bandwidthKbps": latest_metric.bandwidth_kbps,
            }
            if latest_metric
            else None
        ),
        "faceTemplates": list(ai.face_counts_by_user(db, door_id).values()),
        "faceEnrollments": [
            {
                "id": row.id,
                "userId": row.user_id,
                "status": row.status,
                "reason": row.reason,
                "samplesCollected": row.samples_collected,
                "samplesTarget": row.samples_target,
                "updatedAt": row.updated_at,
            }
            for row in enrollments
        ],
        "faceVerifications": [
            {
                "id": row.id,
                "userId": row.user_id,
                "mode": row.mode,
                "result": row.result,
                "similarity": row.similarity,
                "threshold": row.threshold,
                "latencyMs": row.latency_ms,
                "sourceType": row.source_type,
                "createdAt": row.created_at,
            }
            for row in verifications
        ],
        "events": [
            {
                "id": row.id,
                "kind": row.kind,
                "severity": row.severity,
                "sourceType": row.source_type,
                "trackId": row.track_id,
                "personCount": row.person_count,
                "dwellSeconds": row.dwell_seconds,
                "confidence": row.confidence,
                "evidencePath": row.evidence_path,
                "meta": row.meta,
                "occurredAt": row.occurred_at,
            }
            for row in events
        ],
    }


@router.get("/preview.jpg")
def ai_preview(request: Request, _admin: CurrentAdmin):
    worker = request.app.state.ai.get_worker()
    if worker is None:
        return Response(status_code=204)
    jpeg = worker.get_overlay_jpeg()
    if jpeg is None:
        return Response(status_code=204)
    return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.put("/config", status_code=204)
def update_ai_config(
    payload: AIConfigUpdate, request: Request, db: Db, admin: CurrentAdmin, door_id: str = DEFAULT_DOOR
):
    find_active_door(db, door_id)
    ai = request.app.state.ai
    cam, cfg = ai.ensure_door_records(db, door_id)
    now = datetime.now(UTC)

    if payload.ai_enabled is not None:
        cfg.ai_enabled = payload.ai_enabled
    if payload.face_verification_mode is not None:
        cfg.face_verification_mode = payload.face_verification_mode
    if payload.face_threshold is not None:
        cfg.face_threshold = payload.face_threshold
    if payload.person_confidence is not None:
        cfg.person_confidence = payload.person_confidence
    if payload.loitering_seconds is not None:
        cfg.loitering_seconds = payload.loitering_seconds
    if payload.tailgating_window_seconds is not None:
        cfg.tailgating_window_seconds = payload.tailgating_window_seconds
    if payload.idle_fps is not None:
        cfg.idle_fps = payload.idle_fps
    if payload.active_fps is not None:
        cfg.active_fps = payload.active_fps
    if payload.evidence_enabled is not None:
        cfg.evidence_enabled = payload.evidence_enabled
    if payload.source_mode is not None:
        cam.source_mode = payload.source_mode
    if payload.source_uri is not None:
        uri = payload.source_uri.strip()
        if cam.source_mode == "video_file" and uri and uri not in SAMPLE_VIDEOS:
            raise HTTPException(422, "Chỉ cho phép chọn video mẫu hợp lệ trong simulation.")
        if cam.source_mode == "esp32_cam" and uri and not uri.startswith(("http://", "https://")):
            raise HTTPException(422, "URL ESP32-CAM phải dùng http:// hoặc https://.")
        cam.source_uri = uri
    if payload.roi is not None:
        if len(payload.roi) != 4 or any(not (0.0 <= v <= 1.0) for v in payload.roi):
            raise HTTPException(422, "ROI phải gồm 4 tọa độ chuẩn hóa trong [0, 1].")
        cam.roi = payload.roi
    if payload.virtual_line is not None:
        if (
            len(payload.virtual_line) != 2
            or any(len(pt) != 2 or any(not (0.0 <= c <= 1.0) for c in pt) for pt in payload.virtual_line)
        ):
            raise HTTPException(422, "Vạch đếm phải gồm 2 điểm [x, y] trong [0, 1].")
        cam.virtual_line = payload.virtual_line

    cfg.updated_at = now
    record(db, admin, "AI_CONFIG_UPDATED", f"{door_id}/ai={cfg.ai_enabled}/{cam.source_mode}")
    ai.sync_config(db, door_id)
    db.commit()


@router.post("/simulation/control")
def simulation_control(
    payload: SimControlInput, request: Request, db: Db, admin: CurrentAdmin, door_id: str = DEFAULT_DOOR
):
    find_active_door(db, door_id)
    ai = request.app.state.ai
    worker = ai.get_worker()
    if worker is None:
        raise HTTPException(409, "AI Worker chưa được bật cho cửa này.")
    if payload.action == "pause":
        worker.camera.pause()
    elif payload.action == "resume":
        worker.camera.resume()
    elif payload.action == "reset":
        worker.camera.reset()
        worker.tracker.reset()
        worker.loitering.reset()
    elif payload.action == "set_speed":
        worker.camera.set_speed(payload.speed or 1.0)
    elif payload.action == "disconnect_camera":
        if hasattr(worker.camera, "disconnect"):
            worker.camera.disconnect()
        else:
            worker.camera.close()
        worker.buffer.clear()
        worker.step_once(force_infer=True)
    elif payload.action == "reconnect_camera":
        if hasattr(worker.camera, "reconnect"):
            worker.camera.reconnect()
        else:
            worker.camera.open()
        worker.step_once(force_infer=True)
    elif payload.action == "trigger_access_session":
        ai.on_access_granted(door_id, None, "REMOTE_UNLOCK", expected_entries=payload.expected_entries)
    elif payload.action == "synthetic_event":
        from tcp_lock_ai.camera import SyntheticEventSource, SyntheticEventSpec

        if not isinstance(worker.camera, SyntheticEventSource):
            raise HTTPException(409, "Chuyển nguồn camera sang synthetic_events để bơm sự kiện giả lập.")
        worker.camera.enqueue(
            SyntheticEventSpec(
                kind=payload.event_kind or "PERSON_DETECTED",
                track_id=payload.track_id,
                person_count=payload.person_count,
                dwell_seconds=payload.dwell_seconds,
            )
        )
        worker.step_once(force_infer=True)

    record(db, admin, "AI_SIMULATION_CONTROL", f"{door_id}/{payload.action}")
    db.commit()
    return worker.get_status()


@router.post("/face/enroll")
def enroll_face(
    payload: FaceEnrollInput, request: Request, db: Db, admin: CurrentAdmin, door_id: str = DEFAULT_DOOR
):
    from tcp_lock_ai.config import MODELS_DIR, AIConfig
    from tcp_lock_ai.detectors import FacePipeline

    find_active_door(db, door_id)
    person = find_person(db, payload.user_id)
    if not person.active:
        raise HTTPException(409, "Người dùng đã bị vô hiệu hóa.")
    ai = request.app.state.ai
    ai.ensure_door_records(db, door_id)
    now = datetime.now(UTC)
    if payload.sample_key:
        frame = _load_sample_bgr(payload.sample_key)
        if frame is None:
            raise HTTPException(404, "Không tìm thấy ảnh mẫu khuôn mặt.")
        cfg = AIConfig()
        pipe = FacePipeline(
            MODELS_DIR / "face_detection_yunet_2023mar.onnx",
            cfg.sface_model,
            min_face_px=30,
            min_blur_var=15.0,
        )
        res = pipe.extract(frame)
    elif payload.from_camera:
        worker = ai.get_worker()
        if worker is None:
            raise HTTPException(409, "Cần bật AI Worker để chụp khuôn mặt từ camera.")
        res = worker.extract_face_from_latest()
    else:
        raise HTTPException(422, "Chọn sampleKey hoặc fromCamera=true.")

    session = FaceEnrollmentSession(
        id=uuid4(),
        door_id=door_id,
        user_id=person.id,
        status="COMPLETED" if res.ok else "FAILED",
        reason=None if res.ok else res.reason,
        samples_collected=1 if res.ok else 0,
        samples_target=1,
        expires_at=now + timedelta(seconds=60),
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    if res.ok and res.embedding is not None:
        existing = db.scalar(
            select(FaceTemplate).where(
                FaceTemplate.door_id == door_id,
                FaceTemplate.user_id == person.id,
                FaceTemplate.sample_index == payload.sample_index,
            )
        )
        if existing:
            existing.embedding = res.embedding
            existing.quality_score = res.quality_score
            existing.created_at = now
        else:
            db.add(
                FaceTemplate(
                    id=uuid4(),
                    door_id=door_id,
                    user_id=person.id,
                    sample_index=payload.sample_index,
                    embedding=res.embedding,
                    quality_score=res.quality_score,
                    created_at=now,
                )
            )
        record(db, admin, "FACE_ENROLLED", f"{door_id}/{person.code}/sample-{payload.sample_index}")
    db.commit()
    return {
        "sessionId": session.id,
        "status": session.status,
        "reason": res.reason,
        "faceCount": res.face_count,
        "qualityScore": res.quality_score,
        "latencyMs": res.latency_ms,
    }


@router.delete("/face/{user_id}", status_code=204)
def remove_face(user_id: UUID, db: Db, admin: CurrentAdmin, door_id: str = DEFAULT_DOOR):
    find_active_door(db, door_id)
    person = find_person(db, user_id)
    db.execute(delete(FaceTemplate).where(FaceTemplate.door_id == door_id, FaceTemplate.user_id == person.id))
    record(db, admin, "FACE_REVOKED", f"{door_id}/{person.code}")
    db.commit()


@router.post("/face/verify-test")
def test_face_verification(
    payload: FaceVerifyInput, request: Request, db: Db, admin: CurrentAdmin, door_id: str = DEFAULT_DOOR
):
    from tcp_lock_ai.config import MODELS_DIR, AIConfig
    from tcp_lock_ai.detectors import FacePipeline

    find_active_door(db, door_id)
    person = find_person(db, payload.user_id)
    ai = request.app.state.ai
    _, cfg = ai.ensure_door_records(db, door_id)
    now = datetime.now(UTC)
    templates = list(
        db.scalars(
            select(FaceTemplate.embedding).where(
                FaceTemplate.door_id == door_id, FaceTemplate.user_id == person.id
            )
        )
    )
    if payload.sample_key:
        frame = _load_sample_bgr(payload.sample_key)
        if frame is None:
            raise HTTPException(404, "Không tìm thấy ảnh kiểm tra.")
        pipe = FacePipeline(
            MODELS_DIR / "face_detection_yunet_2023mar.onnx",
            AIConfig().sface_model,
            min_face_px=30,
            min_blur_var=15.0,
        )
        res = pipe.verify(frame, templates, threshold=cfg.face_threshold)
        source_type = "VIDEO_SIMULATION"
    elif payload.from_camera:
        worker = ai.get_worker()
        if worker is None:
            raise HTTPException(409, "AI Worker chưa bật.")
        res = worker.verify_face_from_latest(templates, threshold=cfg.face_threshold)
        source_type = worker.camera.source_type
    else:
        raise HTTPException(422, "Chọn sampleKey hoặc fromCamera=true.")

    db.add(
        FaceVerificationAttempt(
            id=uuid4(),
            access_request_id=None,
            door_id=door_id,
            user_id=person.id,
            mode="VERIFY_TEST",
            result=res.reason,
            similarity=res.similarity,
            threshold=res.threshold,
            latency_ms=res.latency_ms,
            source_type=source_type,
            created_at=now,
        )
    )
    db.commit()
    return {
        "matched": res.matched,
        "reason": res.reason,
        "similarity": res.similarity,
        "threshold": res.threshold,
        "latencyMs": res.latency_ms,
    }


@router.get("/metrics")
def read_metrics(
    request: Request, db: Db, _admin: CurrentAdmin, door_id: str = DEFAULT_DOOR, limit: int = Query(30, ge=1, le=200)
):
    cam, _ = request.app.state.ai.ensure_door_records(db, door_id)
    rows = db.scalars(
        select(InferenceMetric)
        .where(InferenceMetric.camera_id == cam.id)
        .order_by(InferenceMetric.recorded_at.desc())
        .limit(limit)
    )
    return [
        {
            "workerState": r.worker_state,
            "runtimeName": r.runtime_name,
            "cpuPercent": r.cpu_percent,
            "ramMb": r.ram_mb,
            "captureFps": r.capture_fps,
            "inferenceFps": r.inference_fps,
            "latencyMs": r.latency_ms,
            "droppedFrames": r.dropped_frames,
            "queueSize": r.queue_size,
            "bandwidthKbps": r.bandwidth_kbps,
            "recordedAt": r.recorded_at,
        }
        for r in rows
    ]


@router.get("/evidence/{filename}")
def read_evidence(filename: str, _admin: CurrentAdmin):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.jpg", filename):
        raise HTTPException(400, "Tên file bằng chứng không hợp lệ.")
    path = (EVIDENCE_DIR / filename).resolve()
    if path.parent != EVIDENCE_DIR.resolve() or not path.is_file():
        raise HTTPException(404, "Không tìm thấy ảnh bằng chứng.")
    return Response(content=path.read_bytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})
