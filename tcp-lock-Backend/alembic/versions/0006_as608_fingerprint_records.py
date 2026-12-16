"""Add AS608 deletion commands and preserve prior bindings for queued events."""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.alter_column("device_commands", "kind", type_=sa.String(24))
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands",
        "kind IN ('REMOTE_UNLOCK','REMOTE_LOCK','ENROLL','DELETE_FINGERPRINT')",
    )
    op.create_table(
        "retired_fingerprints",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("device_id", sa.String(64), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("people.id"), nullable=False),
        sa.Column("retired_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_retired_fingerprints_device_slot", "retired_fingerprints", ["device_id", "slot"])


def downgrade():
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands", "kind IN ('REMOTE_UNLOCK','REMOTE_LOCK','ENROLL')"
    )
    op.alter_column("device_commands", "kind", type_=sa.String(16))
    op.drop_table("retired_fingerprints")
