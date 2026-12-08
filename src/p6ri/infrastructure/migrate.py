"""Upgrade the knowledge database with Alembic, taking a backup first."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from p6ri.adapters.knowledge_db import SCHEMA_REVISION, backup, current_revision

SCRIPTS = Path(__file__).resolve().parents[3] / "migrations" / "knowledge"


def _has_tables(path: Path) -> bool:
    if not path.is_file():
        return False
    connection = sqlite3.connect(path)
    try:
        return connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name='documents'").fetchone() is not None
    finally:
        connection.close()


def upgrade(path: Path) -> str:
    """Bring the database to the revision this code expects. Returns the backup made."""
    from alembic import command  # imported here: only upgrades need it
    from alembic.config import Config

    path = Path(path)
    revision = current_revision(path)
    if revision == SCHEMA_REVISION:
        return ""
    existing = _has_tables(path)
    saved = str(backup(path, "before-upgrade")) if existing else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    config = Config()
    config.set_main_option("script_location", str(SCRIPTS))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.resolve().as_posix()}")
    if existing and revision is None:  # created before Alembic was introduced
        command.stamp(config, "0001")
    command.upgrade(config, SCHEMA_REVISION)
    return saved
