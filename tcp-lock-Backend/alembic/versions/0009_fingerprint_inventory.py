"""Independent keypad management and unassigned fingerprint slots."""
import sqlalchemy as sa

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("fingerprints", "user_id", nullable=True)
    op.alter_column("device_commands", "admin_id", nullable=True)
    op.add_column("devices", sa.Column("fingerprint_inventory_at", sa.TIMESTAMP(timezone=True)))
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands",
        "kind IN ('REMOTE_UNLOCK','ENROLL','DELETE_PRINT','SET_KEYPAD_CODE')",
    )


def downgrade():
    db = op.get_bind()
    if db.scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM fingerprints WHERE user_id IS NULL) OR "
        "EXISTS (SELECT 1 FROM device_commands WHERE admin_id IS NULL OR kind = 'SET_KEYPAD_CODE')"
    )):
        raise RuntimeError("The fingerprint inventory contains data that requires revision 0009.")
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands", "kind IN ('REMOTE_UNLOCK','ENROLL','DELETE_PRINT')",
    )
    op.drop_column("devices", "fingerprint_inventory_at")
    op.alter_column("device_commands", "admin_id", nullable=False)
    op.alter_column("fingerprints", "user_id", nullable=False)
