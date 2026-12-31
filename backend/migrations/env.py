import sys

from pathlib import Path
from logging.config import fileConfig

from alembic import context

# Locate backend directory
BACKEND_DIR = Path(__file__).resolve().parents[1]

# Add backend to Python import path
sys.path.insert(0, str(BACKEND_DIR))


# Import the existing database engine and Base
from app.db.database import engine, Base

# Import models so Alembic can detect all tables
from app.db import ai, models


# Load Alembic configuration
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# SQLAlchemy metadata
target_metadata = Base.metadata


# -----------------------------------------
# OFFLINE MIGRATIONS
# -----------------------------------------

def run_migrations_offline():

    context.configure(
        url=engine.url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# -----------------------------------------
# ONLINE MIGRATIONS
# -----------------------------------------

def run_migrations_online():

    # Reuse the existing database engine
    with engine.connect() as connection:

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


# -----------------------------------------
# EXECUTION
# -----------------------------------------

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
