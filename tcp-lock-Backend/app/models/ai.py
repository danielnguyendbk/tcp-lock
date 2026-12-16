"""SQLAlchemy models for AIoT Edge Intelligence (Cameras, Face Templates, Access Sessions, AIEvents, Metrics)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.schema import Base


class Camera(Base):
    __tablename__ = "cameras"
    __table_args__ = (
        CheckConstraint(
            "source_mode IN ('video_file','image_sequence','synthetic_events','webcam','esp32_cam')",
            name="ck_cameras_source_mode",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    source_mode: Mapped[str] = mapped_column(String(32), server_default="video_file")
    source_uri: Mapped[str] = mapped_column(String(255), server_default="")
    roi: Mapped[list[float]] = mapped_column(JSONB, server_default=text("'[0.05, 0.05, 0.95, 0.95]'::jsonb"))
    virtual_line: Mapped[list[list[float]]] = mapped_column(
        JSONB, server_default=text("'[[0.05, 0.55], [0.95, 0.55]]'::jsonb")
    )
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    online: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    last_frame_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    capture_fps: Mapped[float] = mapped_column(Float, server_default=text("0"))
    inference_fps: Mapped[float] = mapped_column(Float, server_default=text("0"))
    health_status: Mapped[str] = mapped_column(String(32), server_default="OFFLINE")
    last_error: Mapped[str | None] = mapped_column(String(255))


class AIConfiguration(Base):
    __tablename__ = "ai_configurations"
    __table_args__ = (
        CheckConstraint(
            "face_verification_mode IN ('FINGERPRINT_ONLY','FINGERPRINT_AND_FACE','ADAPTIVE_FACE_REQUIRED')",
            name="ck_ai_cfg_face_mode",
        ),
    )

    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"), primary_key=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    face_verification_mode: Mapped[str] = mapped_column(String(32), server_default="FINGERPRINT_ONLY")
    face_threshold: Mapped[float] = mapped_column(Float, server_default=text("0.40"))
    person_confidence: Mapped[float] = mapped_column(Float, server_default=text("0.45"))
    loitering_seconds: Mapped[float] = mapped_column(Float, server_default=text("15.0"))
    tailgating_window_seconds: Mapped[float] = mapped_column(Float, server_default=text("12.0"))
    idle_fps: Mapped[float] = mapped_column(Float, server_default=text("2.0"))
    active_fps: Mapped[float] = mapped_column(Float, server_default=text("10.0"))
    evidence_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))


class FaceTemplate(Base):
    __tablename__ = "face_templates"
    __table_args__ = (
        UniqueConstraint("door_id", "user_id", "sample_index", name="uq_face_template_sample"),
        Index("ix_face_templates_door_user", "door_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"))
    sample_index: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)
    model_name: Mapped[str] = mapped_column(String(64), server_default="sface_2021dec")
    quality_score: Mapped[float] = mapped_column(Float, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))


class FaceEnrollmentSession(Base):
    __tablename__ = "face_enrollment_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','COMPLETED','FAILED','CANCELLED')",
            name="ck_face_enroll_status",
        ),
        Index("ix_face_enroll_door_at", "door_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("people.id"))
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(64))
    samples_collected: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    samples_target: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))


class FaceVerificationAttempt(Base):
    __tablename__ = "face_verification_attempts"
    __table_args__ = (Index("ix_face_verify_door_at", "door_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    access_request_id: Mapped[UUID | None] = mapped_column(unique=True)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("people.id"))
    mode: Mapped[str] = mapped_column(String(32))
    result: Mapped[str] = mapped_column(String(32))
    similarity: Mapped[float | None] = mapped_column(Float)
    threshold: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[float] = mapped_column(Float, server_default=text("0"))
    source_type: Mapped[str] = mapped_column(String(24), server_default="VIDEO_SIMULATION")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))


class AccessSession(Base):
    __tablename__ = "access_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE','COMPLETED','TAILGATING_SUSPECTED','INCONCLUSIVE','CLOSED')",
            name="ck_access_sessions_status",
        ),
        Index("ix_access_sessions_door_at", "door_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    access_event_id: Mapped[UUID | None]
    trigger_kind: Mapped[str] = mapped_column(String(24))
    expected_entries: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    actual_entries: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    actual_exits: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(24), server_default="ACTIVE")
    started_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))


class AIEvent(Base):
    __tablename__ = "ai_events"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('VIDEO_SIMULATION','SYNTHETIC_SIMULATION','LIVE_CAMERA')",
            name="ck_ai_events_source_type",
        ),
        Index("ix_ai_events_door_at", "door_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    door_id: Mapped[str] = mapped_column(ForeignKey("doors.id"))
    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"))
    session_id: Mapped[UUID | None] = mapped_column(ForeignKey("access_sessions.id"))
    kind: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(12))
    source_type: Mapped[str] = mapped_column(String(24))
    track_id: Mapped[int | None] = mapped_column(Integer)
    person_count: Mapped[int | None] = mapped_column(Integer)
    dwell_seconds: Mapped[float | None] = mapped_column(Float)
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence_path: Mapped[str | None] = mapped_column(String(255))
    meta: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    occurred_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))


class InferenceMetric(Base):
    __tablename__ = "inference_metrics"
    __table_args__ = (Index("ix_inference_metrics_cam_at", "camera_id", "recorded_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id"))
    worker_state: Mapped[str] = mapped_column(String(24))
    runtime_name: Mapped[str] = mapped_column(String(64))
    cpu_percent: Mapped[float] = mapped_column(Float)
    ram_mb: Mapped[float] = mapped_column(Float)
    capture_fps: Mapped[float] = mapped_column(Float)
    inference_fps: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[float] = mapped_column(Float)
    dropped_frames: Mapped[int] = mapped_column(Integer)
    queue_size: Mapped[int] = mapped_column(Integer)
    bandwidth_kbps: Mapped[float | None] = mapped_column(Float)
    recorded_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))

