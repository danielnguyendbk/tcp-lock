"""Structured before/after values for policy audit."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = depends_on = None

def upgrade():
    op.add_column("audit_logs", sa.Column("details", JSONB()))

def downgrade():
    op.drop_column("audit_logs", "details")
