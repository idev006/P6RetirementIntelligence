"""Configuration versions in memory (tests) or in the SQLite repository."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from p6ri.adapters.sqlite_store import Database

_TABLE = ("CREATE TABLE IF NOT EXISTS config_versions(version INTEGER PRIMARY KEY, "
          "at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, body TEXT NOT NULL)")


class ConfigConflict(ValueError):
    """Someone else published first; read again before changing."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class InMemoryConfigStore:
    def __init__(self) -> None:
        self._history: list[dict] = []

    def history(self) -> list[dict]:
        return list(self._history)

    def append(self, expected_version: int, values: dict, actor: str, action: str) -> int:
        if expected_version != len(self._history):
            raise ConfigConflict("configuration changed meanwhile")
        self._history.append({"values": dict(values), "actor": actor, "action": action,
                              "at": _now()})
        return len(self._history)


class SqliteConfigStore:
    def __init__(self, database: Database) -> None:
        self._db = database
        with database.transaction() as c:
            c.execute(_TABLE)

    def history(self) -> list[dict]:
        with self._db.transaction() as c:
            rows = c.execute("SELECT at, actor, action, body FROM config_versions "
                             "ORDER BY version").fetchall()
        return [{"at": at, "actor": actor, "action": action, "values": json.loads(body)}
                for at, actor, action, body in rows]

    def append(self, expected_version: int, values: dict, actor: str, action: str) -> int:
        with self._db.transaction() as c:
            current = c.execute("SELECT COUNT(*) FROM config_versions").fetchone()[0]
            if current != expected_version:
                raise ConfigConflict("configuration changed meanwhile")
            c.execute("INSERT INTO config_versions VALUES(?,?,?,?,?)",
                      (current + 1, _now(), actor, action,
                       json.dumps(values, ensure_ascii=False)))
        return current + 1
