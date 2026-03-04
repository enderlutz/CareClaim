"""
Alembic async environment configuration.
Imports all models to ensure they are registered with Base.metadata
before autogenerate scans for changes.
"""
import asyncio
import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config, create_async_engine

# Add backend directory to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load application config
from app.config import settings

# Import Base and ALL models (required for autogenerate)
from app.core.database import Base
from app.models import (  # noqa: F401
    Agency,
    Appeal,
    Claim,
    ClinicalDocument,
    FileUpload,
    Patient,
    ReviewerOverride,
)

# Alembic Config object
config = context.config

# Configure logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set target metadata for autogenerate
target_metadata = Base.metadata

# Async URL for online migrations (asyncpg)
async_db_url = settings.DATABASE_URL
if not async_db_url.startswith("postgresql+asyncpg"):
    async_db_url = async_db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    async_db_url = async_db_url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)

# Sync URL for offline mode only (psycopg2)
sync_db_url = async_db_url.replace("+asyncpg", "+psycopg2")

config.set_main_option("sqlalchemy.url", sync_db_url)


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.
    Emits SQL to stdout without connecting to the database.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run migrations in the current connection context."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_schemas=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """
    Run migrations with async engine.
    Creates an async engine, connects synchronously for Alembic.
    """
    connectable = create_async_engine(async_db_url, poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connected to DB)."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
