"""Reject command-ID reuse with a different non-secret mutation."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("device_commands", sa.Column("request_metadata", JSONB))


def downgrade():
    op.drop_column("device_commands", "request_metadata")
