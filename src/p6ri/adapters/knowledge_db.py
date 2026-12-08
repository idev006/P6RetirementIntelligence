"""Knowledge in SQLite, following the logical entities of blueprint §7.

Versions are append-only: a change is a new row, and publication is checked in code and
guarded by triggers so that published content cannot be edited in place.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

from p6ri.adapters.sqlite_store import Database
from p6ri.domain.faq import (PREVIEW_STATUS, Condition, Evidence, FaqVersion, SearchEntry, Topic,
                             content_hash)
from p6ri.domain.publication import STATUSES, Authorship, publication_problems

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, title TEXT NOT NULL,
       issuer TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS document_versions(id INTEGER PRIMARY KEY,
       document_id TEXT NOT NULL REFERENCES documents(id), sha256 TEXT NOT NULL,
       object_key TEXT NOT NULL, retrieved TEXT NOT NULL DEFAULT '',
       status TEXT NOT NULL DEFAULT 'unreviewed', UNIQUE(document_id, sha256))""",
    """CREATE TABLE IF NOT EXISTS faq_items(id TEXT PRIMARY KEY, category TEXT NOT NULL,
       priority INTEGER NOT NULL DEFAULT 2)""",
    """CREATE TABLE IF NOT EXISTS faq_versions(id INTEGER PRIMARY KEY,
       faq_id TEXT NOT NULL REFERENCES faq_items(id), version INTEGER NOT NULL,
       question TEXT NOT NULL, answer_exact TEXT NOT NULL DEFAULT '',
       applicability TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL,
       effective_from TEXT NOT NULL DEFAULT '', effective_to TEXT NOT NULL DEFAULT '',
       author TEXT NOT NULL DEFAULT '', reviewer TEXT NOT NULL DEFAULT '',
       content_hash TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(faq_id, version))""",
    """CREATE TABLE IF NOT EXISTS document_evidence(id INTEGER PRIMARY KEY,
       document TEXT NOT NULL, quote_exact TEXT NOT NULL, page_locator TEXT NOT NULL,
       url TEXT NOT NULL DEFAULT '', verified_by TEXT NOT NULL DEFAULT '',
       verified_at TEXT NOT NULL DEFAULT '', hash TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS faq_references(
       faq_version_id INTEGER NOT NULL REFERENCES faq_versions(id),
       evidence_id INTEGER NOT NULL REFERENCES document_evidence(id),
       display_order INTEGER NOT NULL, PRIMARY KEY(faq_version_id, display_order))""",
    """CREATE TABLE IF NOT EXISTS faq_search_metadata(faq_id TEXT PRIMARY KEY
       REFERENCES faq_items(id), aliases TEXT NOT NULL DEFAULT '[]',
       topic TEXT NOT NULL DEFAULT '', aspect TEXT NOT NULL DEFAULT '',
       subject TEXT NOT NULL DEFAULT 'self')""",
    """CREATE TABLE IF NOT EXISTS topics(id TEXT PRIMARY KEY, label TEXT NOT NULL,
       keywords TEXT NOT NULL)""",
) + tuple(
    f"""CREATE TRIGGER IF NOT EXISTS {table}_immutable_{action} BEFORE {action} ON {table}
        BEGIN SELECT RAISE(ABORT, 'knowledge history is append-only'); END"""
    for table in ("faq_versions", "faq_references", "document_evidence")
    for action in ("UPDATE", "DELETE"))


class PublicationRefused(ValueError):
    pass


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()


class KnowledgeBase:
    def __init__(self, path: Path) -> None:
        self._db = Database(path)
        with self._db.transaction() as c:
            for statement in _SCHEMA:
                c.execute(statement)

    # ----- writing -----

    def add_document(self, document_id: str, title: str, sha256: str, object_key: str,
                     retrieved: str = "") -> None:
        with self._db.transaction() as c:
            c.execute("INSERT OR IGNORE INTO documents(id,title) VALUES(?,?)", (document_id, title))
            c.execute("INSERT OR IGNORE INTO document_versions(document_id,sha256,object_key,"
                      "retrieved) VALUES(?,?,?,?)", (document_id, sha256, object_key, retrieved))

    def set_topics(self, topics: list[Topic]) -> None:
        with self._db.transaction() as c:
            for t in topics:
                c.execute("INSERT OR REPLACE INTO topics VALUES(?,?,?)",
                          (t.id, t.label, json.dumps(t.keywords, ensure_ascii=False)))

    def register(self, faq_id: str, category: str, priority: int, entry: SearchEntry) -> None:
        """The item and its search metadata. These are not approved content."""
        with self._db.transaction() as c:
            c.execute("INSERT INTO faq_items VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
                      "category=excluded.category, priority=excluded.priority",
                      (faq_id, category, priority))
            c.execute("INSERT OR REPLACE INTO faq_search_metadata VALUES(?,?,?,?,?)",
                      (faq_id, json.dumps(entry.aliases, ensure_ascii=False), entry.topic,
                       entry.aspect, entry.subject))

    def add_version(self, faq: FaqVersion, question: str, who: Authorship = Authorship()) -> int:
        """Append a version (faq.version is ignored). Returns the number, or the latest
        one unchanged when nothing differs."""
        if faq.status not in STATUSES:
            raise ValueError(f"unknown status {faq.status}")
        with self._db.transaction() as c:
            latest = c.execute(
                "SELECT version,status,question,content_hash,author,reviewer FROM faq_versions "
                "WHERE faq_id=? ORDER BY version DESC LIMIT 1", (faq.faq_id,)).fetchone()
            if latest:
                same = content_hash(replace(faq, version=latest[0]))
                if (latest[1], latest[2], latest[3], latest[4], latest[5]) == (
                        faq.status, question, same, who.author, who.reviewer):
                    return latest[0]
            faq = replace(faq, version=(latest[0] if latest else 0) + 1)
            if faq.status == "published":
                problems = publication_problems(faq, who)
                if problems:
                    raise PublicationRefused(f"{faq.faq_id}: {'; '.join(problems)}")
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            applicability = [[x.field, list(x.allowed), x.question] for x in faq.conditions]
            row = c.execute(
                "INSERT INTO faq_versions(faq_id,version,question,answer_exact,applicability,"
                "status,effective_from,effective_to,author,reviewer,content_hash,created) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (faq.faq_id, faq.version, question, faq.answer,
                 json.dumps(applicability, ensure_ascii=False), faq.status,
                 "" if faq.effective_from == date.min else faq.effective_from.isoformat(),
                 faq.effective_to.isoformat() if faq.effective_to else "",
                 who.author, who.reviewer, content_hash(faq), now)).lastrowid
            for order, e in enumerate(faq.evidence):
                evidence_id = c.execute(
                    "INSERT INTO document_evidence(document,quote_exact,page_locator,url,"
                    "verified_by,verified_at,hash) VALUES(?,?,?,?,?,?,?)",
                    (e.document, e.quote, e.locator, e.url,
                     who.reviewer if e.verified else "", now if e.verified else "",
                     _sha(e.document, e.locator, e.quote))).lastrowid
                c.execute("INSERT INTO faq_references VALUES(?,?,?)", (row, evidence_id, order))
        return faq.version

    # ----- reading -----

    def has_versions(self, faq_id: str) -> bool:
        with self._db.transaction() as c:
            return c.execute("SELECT 1 FROM faq_versions WHERE faq_id=?",
                             (faq_id,)).fetchone() is not None

    def _version(self, c, row) -> FaqVersion:
        rid, faq_id, version, answer, applicability, status, since, until, digest = row
        evidence = tuple(
            Evidence(d, loc, q, bool(by), url) for d, loc, q, url, by in c.execute(
                "SELECT e.document,e.page_locator,e.quote_exact,e.url,e.verified_by "
                "FROM faq_references r JOIN document_evidence e ON e.id=r.evidence_id "
                "WHERE r.faq_version_id=? ORDER BY r.display_order", (rid,)))
        return FaqVersion(
            faq_id, version, answer, evidence, status,
            date.fromisoformat(since) if since else date.min,
            date.fromisoformat(until) if until else None,
            tuple(Condition(f, tuple(a), q) for f, a, q in json.loads(applicability)), digest)

    def current(self, faq_id: str, preview: bool = False) -> FaqVersion | None:
        """The version in force. A newer draft never hides what is published."""
        wanted = ["published", "withdrawn", "suspended", "disputed"]
        if preview:
            wanted.append(PREVIEW_STATUS)
        marks = ",".join("?" * len(wanted))
        with self._db.transaction() as c:
            row = c.execute(
                "SELECT id,faq_id,version,answer_exact,applicability,status,effective_from,"
                f"effective_to,content_hash FROM faq_versions WHERE faq_id=? AND status IN ({marks}) "
                "ORDER BY version DESC LIMIT 1", (faq_id, *wanted)).fetchone()
            return self._version(c, row) if row else None

    def searchable(self, preview: bool = False) -> list[SearchEntry]:
        with self._db.transaction() as c:
            rows = c.execute(
                "SELECT m.faq_id,m.aliases,m.topic,m.aspect,m.subject,"
                "(SELECT question FROM faq_versions v WHERE v.faq_id=m.faq_id "
                " ORDER BY version DESC LIMIT 1) FROM faq_search_metadata m ORDER BY m.rowid").fetchall()
        entries = []
        for faq_id, aliases, topic, aspect, subject, question in rows:
            if question and self.current(faq_id, preview):
                entries.append(SearchEntry(faq_id, question, tuple(json.loads(aliases)), topic,
                                           aspect, subject))
        return entries

    def topics(self) -> list[Topic]:
        with self._db.transaction() as c:
            rows = c.execute("SELECT id,label,keywords FROM topics ORDER BY rowid").fetchall()
        return [Topic(i, label, tuple(json.loads(k))) for i, label, k in rows]

    def counts(self) -> dict[str, int]:
        with self._db.transaction() as c:
            result = {name: c.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                      for name in ("documents", "faq_items", "faq_versions", "document_evidence")}
            for status, number in c.execute(
                    "SELECT status, COUNT(*) FROM faq_versions v WHERE version=(SELECT "
                    "MAX(version) FROM faq_versions w WHERE w.faq_id=v.faq_id) GROUP BY status"):
                result[f"latest:{status}"] = number
        return result


class KnowledgeRepository:
    """What the engines need: FaqRepository and SearchCatalog."""

    def __init__(self, base: KnowledgeBase, preview: bool = False) -> None:
        self._base = base
        self._preview = preview

    def get_current(self, faq_id: str) -> FaqVersion | None:
        return self._base.current(faq_id, self._preview)

    def entries(self) -> list[SearchEntry]:
        return self._base.searchable(self._preview)

    def topics(self) -> list[Topic]:
        return self._base.topics()
