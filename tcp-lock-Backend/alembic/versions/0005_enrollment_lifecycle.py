"""Separate enrollment deadlines and reserve unresolved sensor slots."""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("device_commands", sa.Column("enrollment_deadline", sa.TIMESTAMP(timezone=True)))
    op.add_column("device_commands", sa.Column("enrollment_slot_state", sa.String(12)))
    op.create_index(
        "uq_enrollment_reserved_slot", "device_commands", ["device_id", "fingerprint_id"], unique=True,
        postgresql_where=sa.text("enrollment_slot_state IN ('RESERVED','QUARANTINED')"),
    )


def downgrade():
    op.drop_index("uq_enrollment_reserved_slot", table_name="device_commands")
    op.drop_column("device_commands", "enrollment_slot_state")
    op.drop_column("device_commands", "enrollment_deadline")
