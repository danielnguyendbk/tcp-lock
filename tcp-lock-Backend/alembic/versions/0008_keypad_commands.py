"""Device commands for keypad confirmation and fingerprint deletion."""
import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("device_commands", sa.Column("confirm_on_keypad", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands", "kind IN ('REMOTE_UNLOCK','ENROLL','DELETE_PRINT')",
    )


def downgrade():
    deletion = op.get_bind().scalar(sa.text("SELECT 1 FROM device_commands WHERE kind = 'DELETE_PRINT' LIMIT 1"))
    if deletion:
        raise RuntimeError("Cannot downgrade across existing fingerprint deletion commands.")
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint("ck_device_commands_kind", "device_commands", "kind IN ('REMOTE_UNLOCK','ENROLL')")
    op.drop_column("device_commands", "confirm_on_keypad")
