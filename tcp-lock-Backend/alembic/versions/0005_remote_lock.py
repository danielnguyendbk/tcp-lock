"""Allow remote lock commands."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands", "kind IN ('REMOTE_UNLOCK','REMOTE_LOCK','ENROLL')"
    )


def downgrade():
    op.drop_constraint("ck_device_commands_kind", "device_commands", type_="check")
    op.create_check_constraint(
        "ck_device_commands_kind", "device_commands", "kind IN ('REMOTE_UNLOCK','ENROLL')"
    )
