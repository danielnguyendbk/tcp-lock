"""Per-door operational policy and cycle-specific alert deadline."""
import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = depends_on = None
FIELDS = {"door_open_alarm_seconds": 300, "failed_scan_lockout_threshold": 5,
          "failed_scan_cooldown_seconds": 15, "relock_if_not_open_seconds": 5,
          "dual_approval_window_seconds": 30, "config_revision": 1}
def upgrade():
    for name, default in FIELDS.items():
        op.add_column("door_security", sa.Column(name, sa.Integer(), nullable=name == "failed_scan_lockout_threshold", server_default=str(default)))
    op.add_column("devices", sa.Column("config_policy_floor", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("devices", sa.Column("open_alarm_at", sa.TIMESTAMP(timezone=True)))
    op.execute("UPDATE devices SET open_alarm_at = opened_at + interval '300 seconds' WHERE opened_at IS NOT NULL")
    for name, rule in {
        "alarm": "door_open_alarm_seconds BETWEEN 300 AND 3600 AND door_open_alarm_seconds % 60 = 0",
        "threshold": "failed_scan_lockout_threshold IS NULL OR failed_scan_lockout_threshold IN (5,10,15,20)",
        "cooldown": "failed_scan_cooldown_seconds BETWEEN 15 AND 300 AND failed_scan_cooldown_seconds % 15 = 0",
        "relock": "relock_if_not_open_seconds BETWEEN 5 AND 15",
        "dual_window": "dual_approval_window_seconds BETWEEN 30 AND 60 AND dual_approval_window_seconds % 5 = 0",
    }.items():
        op.create_check_constraint("ck_operating_" + name, "door_security", rule)
def downgrade():
    for name in ("alarm", "threshold", "cooldown", "relock", "dual_window"):
        op.drop_constraint("ck_operating_" + name, "door_security")
    op.drop_column("devices", "open_alarm_at")
    op.drop_column("devices", "config_policy_floor")
    for name in FIELDS:
        op.drop_column("door_security", name)
