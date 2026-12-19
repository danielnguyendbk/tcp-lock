from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

import app.models.edge  # noqa: F401
import app.models.mqtt  # noqa: F401
import app.models.policy  # noqa: F401
from alembic import context
from app.core.database import database_url
from app.models.schema import Base


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(database_url(), poolclass=NullPool, hide_parameters=True)
    with engine.connect() as connection:
        migrate(connection)
