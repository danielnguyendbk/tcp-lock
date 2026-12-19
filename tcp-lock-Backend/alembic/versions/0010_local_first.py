"""Device-owned snapshots, revision-bound commands and sequenced events."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("devices", sa.Column("edge_snapshot", JSONB))
    op.add_column("device_commands", sa.Column("edge_action", sa.String(20)))
    op.add_column("device_commands", sa.Column("expected_revision", sa.Integer))
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind",
        "device_commands",
        "kind IN ('REMOTE_UNLOCK','ENROLL','DELETE_PRINT','SET_KEYPAD_CODE','EDGE')",
    )
    op.create_table(
        "edge_events",
        sa.Column("device_id", sa.String(64), sa.ForeignKey("devices.id"), primary_key=True),
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("at", sa.TIMESTAMP(timezone=True)),
        sa.Column("body", JSONB, nullable=False),
    )
    op.create_index("ix_edge_sequence", "edge_events", ["device_id", "sequence"], unique=True)


def downgrade():
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM devices WHERE edge_snapshot IS NOT NULL) "
            "OR EXISTS(SELECT 1 FROM device_commands WHERE kind='EDGE')"
        )
    ):
        raise RuntimeError("Archive local-first state before downgrade.")
    op.drop_table("edge_events")
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind",
        "device_commands",
        "kind IN ('REMOTE_UNLOCK','ENROLL','DELETE_PRINT','SET_KEYPAD_CODE')",
    )
    op.drop_column("device_commands", "expected_revision")
    op.drop_column("device_commands", "edge_action")
    op.drop_column("devices", "edge_snapshot")
