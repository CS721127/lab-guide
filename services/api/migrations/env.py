import logging

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from labguide_api.database import database_url


logging.basicConfig(level=logging.WARNING)
logging.getLogger("alembic").setLevel(logging.INFO)


def run_migrations_offline() -> None:
    context.configure(
        url="postgresql+psycopg://", literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(
        database_url(admin=True), poolclass=NullPool,
        connect_args={"connect_timeout": 3}, hide_parameters=True,
    )
    try:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
