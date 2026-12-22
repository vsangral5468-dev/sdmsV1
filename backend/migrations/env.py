from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from app.main import settings
from app.database import Base
from app import models  # noqa: F401 - registers all models

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.replace("%", "%%"),
)
target_metadata = Base.metadata


def run_migrations_offline():
    url = settings.database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        actual_database = connection.execute(text("SELECT current_database()")).scalar_one()
        # SQLAlchemy 2.x autobegins a transaction for the preflight SELECT.
        # End it before Alembic configures its own migration transaction;
        # otherwise the connection context can roll back all migration DDL.
        connection.commit()
        if not settings.migrations_enabled:
            raise RuntimeError("Alembic migrations are disabled. Set MIGRATIONS_ENABLED=true only for the isolated validation database.")
        if actual_database != settings.migration_database_name:
            raise RuntimeError(
                f"Refusing migrations: connected database '{actual_database}' does not match "
                f"the explicitly approved target '{settings.migration_database_name}'."
            )
        if actual_database in settings.protected_database_names:
            raise RuntimeError(f"Refusing migrations against protected database '{actual_database}'.")
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
