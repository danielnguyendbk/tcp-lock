"""Add AIoT Edge Intelligence tables for cameras, faces, access sessions, AI events, and metrics.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cameras",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("source_mode", sa.String(32), server_default="video_file", nullable=False),
        sa.Column("source_uri", sa.String(255), server_default="", nullable=False),
        sa.Column(
            "roi",
            postgresql.JSONB(),
            server_default=sa.text("'[0.05, 0.05, 0.95, 0.95]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "virtual_line",
            postgresql.JSONB(),
            server_default=sa.text("'[[0.05, 0.55], [0.95, 0.55]]'::jsonb"),
            nullable=False,
        ),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("online", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_frame_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("capture_fps", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("inference_fps", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("health_status", sa.String(32), server_default="OFFLINE", nullable=False),
        sa.Column("last_error", sa.String(255), nullable=True),
        sa.CheckConstraint(
            "source_mode IN ('video_file','image_sequence','synthetic_events','webcam','esp32_cam')",
            name="ck_cameras_source_mode",
        ),
    )

    op.create_table(
        "ai_configurations",
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), primary_key=True),
        sa.Column("ai_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("face_verification_mode", sa.String(32), server_default="FINGERPRINT_ONLY", nullable=False),
        sa.Column("face_threshold", sa.Float(), server_default=sa.text("0.40"), nullable=False),
        sa.Column("person_confidence", sa.Float(), server_default=sa.text("0.45"), nullable=False),
        sa.Column("loitering_seconds", sa.Float(), server_default=sa.text("15.0"), nullable=False),
        sa.Column("tailgating_window_seconds", sa.Float(), server_default=sa.text("12.0"), nullable=False),
        sa.Column("idle_fps", sa.Float(), server_default=sa.text("2.0"), nullable=False),
        sa.Column("active_fps", sa.Float(), server_default=sa.text("10.0"), nullable=False),
        sa.Column("evidence_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.CheckConstraint(
            "face_verification_mode IN ('FINGERPRINT_ONLY','FINGERPRINT_AND_FACE','ADAPTIVE_FACE_REQUIRED')",
            name="ck_ai_cfg_face_mode",
        ),
    )

    op.create_table(
        "face_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("people.id"), nullable=False),
        sa.Column("sample_index", sa.Integer(), nullable=False),
        sa.Column("embedding", sa.LargeBinary(), nullable=False),
        sa.Column("model_name", sa.String(64), server_default="sface_2021dec", nullable=False),
        sa.Column("quality_score", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.UniqueConstraint("door_id", "user_id", "sample_index", name="uq_face_template_sample"),
    )
    op.create_index("ix_face_templates_door_user", "face_templates", ["door_id", "user_id"])

    op.create_table(
        "face_enrollment_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("people.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(64), nullable=True),
        sa.Column("samples_collected", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("samples_target", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','COMPLETED','FAILED','CANCELLED')",
            name="ck_face_enroll_status",
        ),
    )
    op.create_index("ix_face_enroll_door_at", "face_enrollment_sessions", ["door_id", "created_at"])

    op.create_table(
        "face_verification_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("access_request_id", sa.Uuid(), nullable=True, unique=True),
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("people.id"), nullable=True),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("result", sa.String(32), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Float(), server_default=sa.text("0"), nullable=False),
        sa.Column("source_type", sa.String(24), server_default="VIDEO_SIMULATION", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False),
    )
    op.create_index("ix_face_verify_door_at", "face_verification_attempts", ["door_id", "created_at"])

    op.create_table(
        "access_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False),
        sa.Column("access_event_id", sa.Uuid(), nullable=True),
        sa.Column("trigger_kind", sa.String(24), nullable=False),
        sa.Column("expected_entries", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("actual_entries", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("actual_exits", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.String(24), server_default="ACTIVE", nullable=False),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("closed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('ACTIVE','COMPLETED','TAILGATING_SUSPECTED','INCONCLUSIVE','CLOSED')",
            name="ck_access_sessions_status",
        ),
    )
    op.create_index("ix_access_sessions_door_at", "access_sessions", ["door_id", "started_at"])

    op.create_table(
        "ai_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False),
        sa.Column("camera_id", sa.String(64), sa.ForeignKey("cameras.id"), nullable=False),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("access_sessions.id"), nullable=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(12), nullable=False),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=True),
        sa.Column("person_count", sa.Integer(), nullable=True),
        sa.Column("dwell_seconds", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("evidence_path", sa.String(255), nullable=True),
        sa.Column("meta", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("occurred_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('VIDEO_SIMULATION','SYNTHETIC_SIMULATION','LIVE_CAMERA')",
            name="ck_ai_events_source_type",
        ),
    )
    op.create_index("ix_ai_events_door_at", "ai_events", ["door_id", "occurred_at"])

    op.create_table(
        "inference_metrics",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("camera_id", sa.String(64), sa.ForeignKey("cameras.id"), nullable=False),
        sa.Column("worker_state", sa.String(24), nullable=False),
        sa.Column("runtime_name", sa.String(64), nullable=False),
        sa.Column("cpu_percent", sa.Float(), nullable=False),
        sa.Column("ram_mb", sa.Float(), nullable=False),
        sa.Column("capture_fps", sa.Float(), nullable=False),
        sa.Column("inference_fps", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("dropped_frames", sa.Integer(), nullable=False),
        sa.Column("queue_size", sa.Integer(), nullable=False),
        sa.Column("bandwidth_kbps", sa.Float(), nullable=True),
        sa.Column("recorded_at", sa.TIMESTAMP(timezone=True), nullable=False),
    )
    op.create_index("ix_inference_metrics_cam_at", "inference_metrics", ["camera_id", "recorded_at"])


def downgrade() -> None:
    op.drop_index("ix_inference_metrics_cam_at", table_name="inference_metrics")
    op.drop_table("inference_metrics")
    op.drop_index("ix_ai_events_door_at", table_name="ai_events")
    op.drop_table("ai_events")
    op.drop_index("ix_access_sessions_door_at", table_name="access_sessions")
    op.drop_table("access_sessions")
    op.drop_index("ix_face_verify_door_at", table_name="face_verification_attempts")
    op.drop_table("face_verification_attempts")
    op.drop_index("ix_face_enroll_door_at", table_name="face_enrollment_sessions")
    op.drop_table("face_enrollment_sessions")
    op.drop_index("ix_face_templates_door_user", table_name="face_templates")
    op.drop_table("face_templates")
    op.drop_table("ai_configurations")
    op.drop_table("cameras")
