"""Add per-door PIN credentials and track access auth method."""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pin_credentials",
        sa.Column("door_id", sa.String(64), sa.ForeignKey("doors.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("people.id"), nullable=False),
        sa.Column("pin_digest", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("door_id", "user_id"),
        sa.UniqueConstraint("door_id", "pin_digest", name="uq_pin_credentials_door_digest"),
    )
    op.create_index("ix_pin_credentials_user_id", "pin_credentials", ["user_id"])

    op.add_column(
        "access_logs",
        sa.Column("auth_method", sa.String(16), server_default="FINGERPRINT", nullable=False),
    )
    op.create_check_constraint(
        "ck_access_logs_auth_method",
        "access_logs",
        "auth_method IN ('FINGERPRINT','PIN')",
    )
    op.alter_column("dual_sessions", "first_slot", existing_type=sa.Integer(), nullable=True)


def downgrade():
    op.alter_column("dual_sessions", "first_slot", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint("ck_access_logs_auth_method", "access_logs", type_="check")
    op.drop_column("access_logs", "auth_method")
    op.drop_index("ix_pin_credentials_user_id", table_name="pin_credentials")
    op.drop_table("pin_credentials")

