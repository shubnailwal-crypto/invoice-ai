import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from api.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Read the URL from the environment so credentials never live in alembic.ini.
url = config.get_main_option("sqlalchemy.url") or os.environ["DATABASE_URL"]
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
