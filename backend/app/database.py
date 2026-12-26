"""SQLAlchemy engine/session setup for SQLite local development."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATABASE_URL, PROJECT_ROOT, STORAGE_ROOT


class Base(DeclarativeBase):
	pass


if DATABASE_URL.startswith("sqlite:"):
	STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
	engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
	engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
	database = SessionLocal()
	try:
		yield database
	finally:
		database.close()


def init_db() -> None:
	from app.models import entities  # noqa: F401

	config_path = PROJECT_ROOT / "backend" / "alembic.ini"
	migrations_path = PROJECT_ROOT / "backend" / "migrations"
	alembic_config = AlembicConfig(str(config_path))
	alembic_config.set_main_option("script_location", str(migrations_path))
	alembic_config.set_main_option("sqlalchemy.url", DATABASE_URL.replace("%", "%%"))

	inspector = inspect(engine)
	existing_tables = set(inspector.get_table_names())
	expected_tables = set(Base.metadata.tables)
	if "alembic_version" not in existing_tables and existing_tables.intersection(expected_tables):
		if not expected_tables.issubset(existing_tables):
			raise RuntimeError("Base SQLite partielle sans historique Alembic; sauvegarder puis migrer manuellement.")
		for table_name in expected_tables:
			actual_columns = {column["name"] for column in inspector.get_columns(table_name)}
			expected_columns = set(Base.metadata.tables[table_name].columns.keys())
			if not expected_columns.issubset(actual_columns):
				missing = sorted(expected_columns - actual_columns)
				raise RuntimeError(f"Schéma SQLite ancien pour {table_name}; colonnes manquantes: {missing}.")
		# Adopt a complete pre-Alembic development schema; never stamp a partial DB.
		command.stamp(alembic_config, "head")
	else:
		command.upgrade(alembic_config, "head")
