"""Register the initial project door and virtual device."""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    doors = sa.table("doors", sa.column("id"), sa.column("name"), sa.column("location"))
    devices = sa.table("devices", sa.column("id"), sa.column("door_id"))
    op.bulk_insert(doors, [{"id": "DOOR-001", "name": "Cửa chính", "location": "Tầng 1 · Phòng Lab"}])
    op.bulk_insert(devices, [{"id": "SIM-001", "door_id": "DOOR-001"}])


def downgrade():
    op.execute("DELETE FROM devices WHERE id = 'SIM-001'")
    op.execute("DELETE FROM doors WHERE id = 'DOOR-001'")
