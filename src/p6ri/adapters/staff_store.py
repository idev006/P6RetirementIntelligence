"""Staff accounts of the FAQ studio, in the state database. Passwords are kept only as scrypt hashes."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from p6ri.adapters.sqlite_store import Database

_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)


class SqliteStaff:
    def __init__(self, database: Database) -> None:
        self._db = database

    def count(self) -> int:
        with self._db.transaction() as c:
            return c.execute("SELECT COUNT(*) FROM staff").fetchone()[0]

    def add(self, name: str, role: str, password: str) -> None:
        salt = secrets.token_bytes(16)
        with self._db.transaction() as c:
            if c.execute("SELECT 1 FROM staff WHERE key=?", (name.casefold(),)).fetchone():
                raise ValueError("มีชื่อนี้อยู่แล้ว")
            c.execute("INSERT INTO staff(key,name,role,salt,hash,active,created) VALUES(?,?,?,?,?,1,?)",
                      (name.casefold(), name, role, salt, _hash(password, salt), time.time()))

    def check(self, name: str, password: str) -> tuple[str, str] | None:
        """(name, role) when the password is right for an active account."""
        with self._db.transaction() as c:
            row = c.execute("SELECT name,role,salt,hash,active FROM staff WHERE key=?",
                            (name.casefold(),)).fetchone()
        salt = row[2] if row else b"\0" * 16  # the same work either way, so timing tells nothing
        same = hmac.compare_digest(_hash(password, salt), row[3] if row else b"\0" * 32)
        return (row[0], row[1]) if row and row[4] and same else None

    def role_of(self, name: str) -> tuple[str, str] | None:
        """(name, role) of an active account, for a signed-in person on each request."""
        with self._db.transaction() as c:
            row = c.execute("SELECT name,role FROM staff WHERE key=? AND active=1",
                            (name.casefold(),)).fetchone()
        return tuple(row) if row else None

    def listing(self) -> list[dict]:
        with self._db.transaction() as c:
            return [{"name": n, "role": r, "active": bool(a)} for n, r, a in
                    c.execute("SELECT name,role,active FROM staff ORDER BY created")]

    def heads(self) -> list[str]:
        with self._db.transaction() as c:
            return [r[0] for r in c.execute("SELECT name FROM staff WHERE role='head' AND active=1")]

    def _update(self, name: str, **changes) -> None:
        with self._db.transaction() as c:
            done = c.execute(f"UPDATE staff SET {', '.join(f'{k}=?' for k in changes)} WHERE key=?",
                             (*changes.values(), name.casefold())).rowcount
        if not done:
            raise ValueError("ไม่พบชื่อนี้")

    def set_role(self, name: str, role: str) -> None:
        self._update(name, role=role)

    def set_active(self, name: str, active: bool) -> None:
        self._update(name, active=int(active))

    def set_password(self, name: str, password: str) -> None:
        salt = secrets.token_bytes(16)
        self._update(name, salt=salt, hash=_hash(password, salt))
