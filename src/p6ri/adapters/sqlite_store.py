"""Durable state for the portable profile (PORT-01): inbox, outbox, sessions, gaps, budget.

Each operation uses its own connection and an immediate transaction, so threads and
processes cannot interleave a read with its write.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

from p6ri.application.ports import Clock
from p6ri.domain.messages import InboundMessage
from p6ri.domain.session import RETENTION_DAYS, Session

log = logging.getLogger(__name__)
SCHEMA_VERSION = 1
REPLY_WINDOW_SECONDS = 60  # a reply token is not usable after about a minute
ALERT_LEVELS = (0.5, 0.75, 0.9)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox(event_id TEXT PRIMARY KEY, user_key TEXT NOT NULL,
  timestamp_ms INTEGER NOT NULL, redelivery INTEGER NOT NULL, text TEXT, reply_token TEXT,
  status TEXT NOT NULL, received REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outbox(event_id TEXT PRIMARY KEY, status TEXT NOT NULL,
  updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(user_key TEXT PRIMARY KEY, version INTEGER NOT NULL,
  updated TEXT, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gaps(id INTEGER PRIMARY KEY, day TEXT NOT NULL, code TEXT NOT NULL,
  topic TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lesson_dismissals(key TEXT PRIMARY KEY, by TEXT NOT NULL, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY, day TEXT NOT NULL,
  conversation TEXT NOT NULL, text TEXT NOT NULL, code TEXT NOT NULL, faq_ids TEXT NOT NULL,
  user_key TEXT NOT NULL DEFAULT '', at TEXT NOT NULL DEFAULT '', reply TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS identities(user_key TEXT PRIMARY KEY, line_user_id TEXT NOT NULL,
  consented_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invites(code_hash TEXT PRIMARY KEY, uses_left INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS staff(key TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL,
  salt BLOB NOT NULL, hash BLOB NOT NULL, active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS guests(user_key TEXT PRIMARY KEY, added REAL NOT NULL);
CREATE TABLE IF NOT EXISTS budget(id TEXT PRIMARY KEY, month TEXT NOT NULL, usd REAL NOT NULL,
  settled INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS job_runs(id INTEGER PRIMARY KEY, job TEXT NOT NULL, trigger TEXT NOT NULL,
  by TEXT NOT NULL, started TEXT NOT NULL, finished TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '');
"""


class Transactions:
    """Immediate transactions on one SQLite file, one connection each."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def transaction(self):
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")
        finally:
            connection.close()


class Database(Transactions):
    """The state database (inbox, sessions, budget); it creates its own tables."""

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise RuntimeError(f"unsupported database schema version {version}")
            for statement in _SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            columns = [row[1] for row in connection.execute("PRAGMA table_info(questions)")]
            for name in ("user_key", "at", "reply"):  # columns added after the first release
                if name not in columns:
                    connection.execute(f"ALTER TABLE questions ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


class SqliteInbox:
    """Stored before the channel is acknowledged; text and token are erased once handled."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def add(self, message: InboundMessage) -> bool:
        with self._db.transaction() as c:
            cursor = c.execute(
                "INSERT OR IGNORE INTO inbox VALUES(?,?,?,?,?,?,'received',?)",
                (message.event_id, message.user_key, message.timestamp_ms,
                 int(message.redelivery), message.text, message.reply_token, time.time()))
            return cursor.rowcount == 1

    def finish(self, event_id: str, status: str = "processed") -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE inbox SET status=?, text=NULL, reply_token=NULL WHERE event_id=?",
                      (status, event_id))

    def recover(self, now: float | None = None) -> list[InboundMessage]:
        """After a restart: expire what can no longer be answered, return the rest."""
        limit = (now or time.time()) - REPLY_WINDOW_SECONDS
        with self._db.transaction() as c:
            c.execute("UPDATE inbox SET status='expired', text=NULL, reply_token=NULL "
                      "WHERE status='received' AND received<?", (limit,))
            rows = c.execute(
                "SELECT event_id,user_key,timestamp_ms,redelivery,text,reply_token FROM inbox "
                "WHERE status='received' AND event_id NOT IN (SELECT event_id FROM outbox) "
                "ORDER BY timestamp_ms").fetchall()
        return [InboundMessage(r[0], r[1], r[2], bool(r[3]), r[4], r[5]) for r in rows]


class SqliteOutbox:
    """One delivery attempt per event. An unconfirmed attempt is never repeated blindly."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def begin(self, event_id: str) -> bool:
        with self._db.transaction() as c:
            cursor = c.execute("INSERT OR IGNORE INTO outbox VALUES(?,'sending',?)",
                               (event_id, time.time()))
            return cursor.rowcount == 1

    def end(self, event_id: str, delivered: bool) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE outbox SET status=?, updated=? WHERE event_id=?",
                      ("sent" if delivered else "uncertain", time.time(), event_id))

    def status(self, event_id: str) -> str:
        with self._db.transaction() as c:
            row = c.execute("SELECT status FROM outbox WHERE event_id=?", (event_id,)).fetchone()
        return row[0] if row else ""


class SqliteJobRuns:
    """One row per start of a scheduled job, with how it ended. Times are ISO strings in Thai time."""

    def __init__(self, database: Database, stale_minutes: int = 30) -> None:
        self._db = database
        self._stale = timedelta(minutes=stale_minutes)

    def start(self, job: str, trigger: str, by: str, at: str) -> int | None:
        now = datetime.fromisoformat(at)
        with self._db.transaction() as c:
            for run_id, started in c.execute("SELECT id,started FROM job_runs WHERE job=? AND status='running'", (job,)).fetchall():
                if now - datetime.fromisoformat(started) <= self._stale:
                    return None  # one is running
                c.execute("UPDATE job_runs SET status='failed', finished=?, summary='ไม่มีผลกลับมาเกินเวลา ถือว่าสะดุด' WHERE id=?",
                          (at, run_id))
            return c.execute("INSERT INTO job_runs(job,trigger,by,started,status) VALUES(?,?,?,?,'running')",
                             (job, trigger, by, at)).lastrowid

    def finish(self, run_id: int, ok: bool, summary: str, at: str) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE job_runs SET status=?, finished=?, summary=? WHERE id=? AND status='running'",
                      ("ok" if ok else "failed", at, summary[:500], run_id))

    def finish_latest(self, job: str, ok: bool, summary: str, at: str) -> None:
        """For the job itself to say how it ended, even when the process that started it is gone."""
        with self._db.transaction() as c:
            c.execute("UPDATE job_runs SET status=?, finished=?, summary=? WHERE id=("
                      "SELECT id FROM job_runs WHERE job=? AND status='running' ORDER BY id DESC LIMIT 1)",
                      ("ok" if ok else "failed", at, summary[:500], job))

    def recent(self, job: str, count: int) -> list[dict]:
        with self._db.transaction() as c:
            rows = c.execute("SELECT id,trigger,by,started,finished,status,summary FROM job_runs WHERE job=? "
                             "ORDER BY id DESC LIMIT ?", (job, count)).fetchall()
        keys = ("id", "trigger", "by", "started", "finished", "status", "summary")
        return [dict(zip(keys, r)) for r in rows]

    def last_started_day(self, job: str) -> str:
        with self._db.transaction() as c:
            row = c.execute("SELECT substr(started,1,10) FROM job_runs WHERE job=? ORDER BY id DESC LIMIT 1", (job,)).fetchone()
        return row[0] if row else ""


class SqliteGuests:
    """People let in by an invitation code. Only hashes of codes and pseudonyms are kept."""

    def __init__(self, database: Database) -> None:
        self._db = database

    @staticmethod
    def _hash(code: str) -> str:
        return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()

    def invite(self, code: str, uses: int = 1) -> None:
        with self._db.transaction() as c:
            c.execute("INSERT OR REPLACE INTO invites VALUES(?,?)", (self._hash(code), uses))

    def redeem(self, code: str, user_key: str) -> bool:
        with self._db.transaction() as c:
            used = c.execute("UPDATE invites SET uses_left=uses_left-1 WHERE code_hash=? AND uses_left>0",
                             (self._hash(code),)).rowcount
            if used:
                c.execute("INSERT OR IGNORE INTO guests VALUES(?,?)", (user_key, time.time()))
        return bool(used)

    def admitted(self, user_key: str) -> bool:
        with self._db.transaction() as c:
            return c.execute("SELECT 1 FROM guests WHERE user_key=?", (user_key,)).fetchone() is not None

    def count(self) -> int:
        with self._db.transaction() as c:
            return c.execute("SELECT COUNT(*) FROM guests").fetchone()[0]

    def revoke(self) -> int:
        """Forget every open code and everyone let in by a code."""
        with self._db.transaction() as c:
            c.execute("DELETE FROM invites")
            return c.execute("DELETE FROM guests").rowcount


class StaleSession(RuntimeError):
    """Another writer changed the session first."""


class SqliteSessions:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._db = database
        cutoff = (clock.today() - timedelta(days=RETENTION_DAYS)).isoformat()
        with self._db.transaction() as c:
            c.execute("DELETE FROM sessions WHERE updated < ?", (cutoff,))

    def get(self, user: str) -> Session:
        with self._db.transaction() as c:
            row = c.execute("SELECT version, body FROM sessions WHERE user_key=?",
                            (user,)).fetchone()
        if not row:
            return Session()
        data = json.loads(row[1])
        for name in ("options", "last", "compared"):
            data[name] = tuple(data[name])
        data["related"] = tuple(data.get("related", ()))
        data["history"] = tuple(tuple(item) for item in data["history"])
        data["updated"] = date.fromisoformat(data["updated"]) if data["updated"] else None
        return Session(**{**data, "version": row[0]})

    def save(self, user: str, session: Session) -> None:
        body = asdict(session) | {
            "facts": dict(session.facts),
            "updated": session.updated.isoformat() if session.updated else ""}
        with self._db.transaction() as c:
            row = c.execute("SELECT version FROM sessions WHERE user_key=?", (user,)).fetchone()
            if (row[0] if row else 0) != session.version:
                raise StaleSession("session changed since it was read")
            c.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?,?)",
                      (user, session.version + 1, body["updated"],
                       json.dumps(body, ensure_ascii=False)))

    def delete(self, user: str) -> None:
        with self._db.transaction() as c:
            c.execute("DELETE FROM sessions WHERE user_key=?", (user,))


class SqliteGaps:
    def __init__(self, database: Database, clock: Clock) -> None:
        self._db = database
        self._clock = clock

    def record(self, code: str, topic: str) -> None:
        with self._db.transaction() as c:
            c.execute("INSERT INTO gaps(day,code,topic) VALUES(?,?,?)",
                      (self._clock.today().isoformat(), code, topic))


class SqliteQuestions:
    """Conversation history, for analysis. Stays in this database; old rows are removed."""

    def __init__(self, database: Database, clock: Clock) -> None:
        self._db = database
        self._clock = clock

    def record(self, conversation: str, text: str, code: str, faq_ids: str, keep_days: int,
               user_key: str = "", reply: str = "") -> None:
        today = self._clock.today()
        with self._db.transaction() as c:
            c.execute("DELETE FROM questions WHERE day < ?",
                      ((today - timedelta(days=keep_days)).isoformat(),))
            c.execute("INSERT INTO questions(day,conversation,text,code,faq_ids,user_key,at,reply) "
                      "VALUES(?,?,?,?,?,?,?,?)",
                      (today.isoformat(), conversation, text, code, faq_ids, user_key,
                       datetime.now().isoformat(timespec="seconds"), reply))

    def rows(self) -> list[tuple[str, str, str, str, str]]:
        with self._db.transaction() as c:
            return c.execute("SELECT day,conversation,text,code,faq_ids FROM questions "
                             "ORDER BY id").fetchall()

    def dismissed(self) -> set[str]:
        with self._db.transaction() as c:
            return {row[0] for row in c.execute("SELECT key FROM lesson_dismissals")}

    def dismiss(self, key: str, by: str) -> None:
        with self._db.transaction() as c:
            c.execute("INSERT OR REPLACE INTO lesson_dismissals VALUES(?,?,?)",
                      (key, by, self._clock.today().isoformat()))

    def unmet(self, codes: tuple[str, ...], days: int) -> list[tuple[str, str]]:
        """(day, text) of turns that ended with one of these codes. No user key, no identity."""
        since = (self._clock.today() - timedelta(days=days)).isoformat()
        marks = ",".join("?" * len(codes))
        with self._db.transaction() as c:
            return c.execute(f"SELECT day,text FROM questions WHERE day>=? AND code IN ({marks}) "
                             "ORDER BY id", (since, *codes)).fetchall()

    def rows_with_identity(self) -> list[tuple[str, str, str, str, str, str]]:
        """As rows(), plus the LINE user id of users who consented (else empty)."""
        with self._db.transaction() as c:
            return c.execute(
                "SELECT q.day,q.conversation,q.text,q.code,q.faq_ids,COALESCE(i.line_user_id,'') "
                "FROM questions q LEFT JOIN identities i ON i.user_key=q.user_key AND q.user_key<>'' "
                "ORDER BY q.id").fetchall()

    def history(self) -> list[tuple[str, str, str, str, str, str, str]]:
        """(time, LINE user id, conversation, message, reply, outcome, FAQ ids) in order."""
        with self._db.transaction() as c:
            return c.execute(
                "SELECT CASE WHEN q.at='' THEN q.day ELSE q.at END, COALESCE(i.line_user_id,''), "
                "q.conversation, q.text, q.reply, q.code, q.faq_ids FROM questions q "
                "LEFT JOIN identities i ON i.user_key=q.user_key AND q.user_key<>'' ORDER BY q.id"
            ).fetchall()

    def has_consent(self, user_key: str) -> bool:
        with self._db.transaction() as c:
            return c.execute("SELECT 1 FROM identities WHERE user_key=?",
                             (user_key,)).fetchone() is not None

    def consent(self, user_key: str, line_user_id: str) -> None:
        with self._db.transaction() as c:
            c.execute("INSERT OR REPLACE INTO identities VALUES(?,?,?)",
                      (user_key, line_user_id, self._clock.today().isoformat()))

    def withdraw(self, user_key: str) -> None:
        """Forget who this is; the questions stay, no longer linked to anyone."""
        with self._db.transaction() as c:
            c.execute("PRAGMA secure_delete=ON")
            c.execute("DELETE FROM identities WHERE user_key=?", (user_key,))
            c.execute("UPDATE questions SET user_key='' WHERE user_key=?", (user_key,))

    def forget_person(self, line_user_id: str) -> int:
        """A request to be erased: remove the person's questions and identity."""
        with self._db.transaction() as c:
            c.execute("PRAGMA secure_delete=ON")
            keys = [r[0] for r in c.execute("SELECT user_key FROM identities WHERE line_user_id=?",
                                            (line_user_id,))]
            removed = sum(c.execute("DELETE FROM questions WHERE user_key=?", (k,)).rowcount
                          for k in keys)
            c.execute("DELETE FROM identities WHERE line_user_id=?", (line_user_id,))
        return removed

    def erase(self) -> int:
        with self._db.transaction() as c:
            return c.execute("DELETE FROM questions").rowcount


class SqliteBudgetLedger:
    def __init__(self, database: Database, clock: Clock,
                 monthly_usd: float | Callable[[], float]) -> None:
        self._db = database
        self._clock = clock
        self._limit = monthly_usd

    @property
    def limit(self) -> float:
        """Read at each reservation, so lowering the budget applies at once."""
        return self._limit() if callable(self._limit) else self._limit

    def _month(self) -> str:
        return self._clock.today().strftime("%Y-%m")  # clock is Asia/Bangkok

    def _used(self, connection) -> float:
        return connection.execute("SELECT COALESCE(SUM(usd),0) FROM budget WHERE month=?",
                                  (self._month(),)).fetchone()[0]

    def used(self) -> float:
        with self._db.transaction() as c:
            return self._used(c)

    def reserve(self, usd: float) -> str | None:
        # Read the limit first: it may itself query this database, which is locked below.
        limit = self.limit
        with self._db.transaction() as c:
            before = self._used(c)
            if usd < 0 or before + usd > limit:
                return None
            reservation = uuid.uuid4().hex
            c.execute("INSERT INTO budget VALUES(?,?,?,0)", (reservation, self._month(), usd))
        for level in ALERT_LEVELS:
            if before < level * limit <= before + usd:
                log.warning("AI budget reached %d%% of this month", level * 100)
        return reservation

    def settle(self, reservation: str, usd: float) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE budget SET usd=?, settled=1 WHERE id=?", (usd, reservation))

    def release(self, reservation: str) -> None:
        with self._db.transaction() as c:
            c.execute("DELETE FROM budget WHERE id=? AND settled=0", (reservation,))
