"""Knowledge store in SQLite (docs/design/KNOWLEDGE_STORE.md).

What users receive is the latest release minus active holds. Content history is
append-only; the schema is created and changed only by migrations.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

from p6ri.adapters import faq_status
from p6ri.adapters.sqlite_store import Transactions
from p6ri.domain.faq import (PREVIEW_STATUS, Condition, Evidence, FaqVersion, SearchEntry, Topic,
                             content_hash)
from p6ri.domain.publication import HIDDEN_AUTHORS, Authorship, publication_problems, stage

SCHEMA_REVISION = "0007"
BACKUPS_KEPT = 30


class PublicationRefused(ValueError):
    pass


def current_revision(path: Path) -> str | None:
    if not Path(path).is_file():
        return None
    connection = sqlite3.connect(path)
    try:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else None
    except sqlite3.OperationalError:
        return None
    finally:
        connection.close()


def backup(path: Path, reason: str) -> Path:
    """A consistent copy next to the database, in backups/. Old copies are pruned."""
    path = Path(path)
    folder = path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = folder / f"{path.stem}-{stamp}-{reason}.db"
    source, copy = sqlite3.connect(path), sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        source.close()
        copy.close()
    for old in sorted(folder.glob(f"{path.stem}-*.db"))[:-BACKUPS_KEPT]:
        old.unlink()
    return target


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()


class KnowledgeBase:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        revision = current_revision(self.path)
        if revision != SCHEMA_REVISION:
            raise RuntimeError(f"knowledge database is at revision {revision}, this code needs "
                               f"{SCHEMA_REVISION}: run scripts/knowledge.py upgrade")
        self._db = Transactions(self.path)
        with self._db.transaction() as c:
            if not faq_status.in_step(c):  # first start after the upgrade, or a table that was thrown away
                faq_status.rebuild(c)

    def rebuild_status(self) -> int:
        """Throw the list's read model away and make it again from the content (for repair and tests)."""
        with self._db.transaction() as c:
            return faq_status.rebuild(c)

    def backup(self, reason: str) -> Path:
        return backup(self.path, reason)

    def _audit(self, c, actor: str, action: str, entity: str, entity_id: str) -> None:
        c.execute("INSERT INTO audit_events(at,actor,action,entity,entity_id) VALUES(?,?,?,?,?)",
                  (_now(), actor, action, entity, entity_id))

    # ----- documents -----

    def add_document(self, document_id: str, title: str, sha256: str, object_key: str,
                     retrieved: str = "", issuer: str = "", actor: str = "") -> None:
        with self._db.transaction() as c:
            c.execute("INSERT INTO documents(id,title,issuer) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
                      "title=excluded.title", (document_id, title, issuer))
            if actor:
                self._audit(c, actor, "add_document", "document", document_id)
            c.execute("INSERT OR IGNORE INTO document_versions(document_id,sha256,object_key,"
                      "retrieved) VALUES(?,?,?,?)", (document_id, sha256, object_key, retrieved))

    def _document_version(self, c, name: str) -> int | None:
        row = c.execute(
            "SELECT v.id FROM document_versions v JOIN documents d ON d.id=v.document_id "
            "WHERE d.id=? OR d.title=? ORDER BY v.id DESC LIMIT 1", (name, name)).fetchone()
        return row[0] if row else None

    def set_document_status(self, document_id: str, status: str, actor: str) -> list[str]:
        """'current', 'superseded' or 'revoked'. Published FAQs citing a withdrawn document
        are held at once; the returned ids are what an expert must review."""
        if status not in ("unreviewed", "current", "superseded", "revoked"):
            raise ValueError(f"unknown document status {status}")
        with self._db.transaction() as c:
            version = self._document_version(c, document_id)
            if version is None:
                raise ValueError(f"unknown document {document_id}")
            c.execute("UPDATE document_versions SET status=? WHERE id=?", (status, version))
            self._audit(c, actor, status, "document", document_id)
            impacted = []
            if status in ("superseded", "revoked"):
                impacted = [r[0] for r in c.execute(
                    "SELECT DISTINCT v.faq_id FROM release_items i JOIN faq_versions v "
                    "ON v.id=i.faq_version_id JOIN faq_references r ON r.faq_version_id=v.id "
                    "JOIN evidence e ON e.id=r.evidence_id WHERE e.document_version_id=? "
                    "AND i.release_id=(SELECT MAX(id) FROM releases)", (version,))]
                for faq_id in impacted:
                    self._hold(c, faq_id, "suspended", actor)
        return impacted

    # ----- backlog and search metadata (not approved content) -----

    def set_topics(self, topics: list[Topic]) -> None:
        with self._db.transaction() as c:
            for t in topics:
                c.execute("INSERT OR REPLACE INTO topics VALUES(?,?,?)",
                          (t.id, t.label, json.dumps(t.keywords, ensure_ascii=False)))

    def register(self, entry: SearchEntry, category: str, priority: int,
                 source: str = "ai_draft") -> None:
        code = entry.faq_id[:3] if entry.faq_id[:1] == "C" and "-" in entry.faq_id else "TRIAL"
        with self._db.transaction() as c:
            c.execute("INSERT OR IGNORE INTO categories(code,name) VALUES(?,?)", (code, category))
            c.execute(
                "INSERT INTO faq_items(id,category_code,priority,question_draft,topic_id,aspect,"
                "subject) VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "priority=excluded.priority, question_draft=excluded.question_draft, "
                "topic_id=excluded.topic_id, aspect=excluded.aspect, subject=excluded.subject",
                (entry.faq_id, code, priority, entry.question, entry.topic, entry.aspect,
                 entry.subject))
            for text in entry.aliases:
                c.execute("INSERT OR IGNORE INTO phrasings(faq_id,text,source) VALUES(?,?,?)",
                          (entry.faq_id, text, source))
            faq_status.refresh(c, [entry.faq_id])

    # ----- content versions and review -----

    def has_versions(self, faq_id: str) -> bool:
        with self._db.transaction() as c:
            return c.execute("SELECT 1 FROM faq_versions WHERE faq_id=?", (faq_id,)).fetchone() is not None

    def add_version(self, faq: FaqVersion, question: str, author: str = "") -> int:
        """Append a draft version (faq.version and faq.status are ignored)."""
        if faq.key and faq.key not in faq.answer:
            raise ValueError("the key sentences must be copied from the answer")
        with self._db.transaction() as c:
            latest = c.execute("SELECT version,question,content_hash,author FROM faq_versions "
                               "WHERE faq_id=? ORDER BY version DESC LIMIT 1",
                               (faq.faq_id,)).fetchone()
            if latest and (latest[1], latest[2], latest[3]) == (
                    question, content_hash(replace(faq, version=latest[0])), author):
                return latest[0]
            faq = replace(faq, version=(latest[0] if latest else 0) + 1)
            row = c.execute(
                "INSERT INTO faq_versions(faq_id,version,question,answer_exact,effective_from,"
                "effective_to,content_hash,author,created,answer_spoken,answer_key) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (faq.faq_id, faq.version, question, faq.answer,
                 "" if faq.effective_from == date.min else faq.effective_from.isoformat(),
                 faq.effective_to.isoformat() if faq.effective_to else "",
                 content_hash(faq), author, _now(), faq.spoken, faq.key)).lastrowid
            for position, x in enumerate(faq.conditions):
                c.execute("INSERT INTO faq_conditions VALUES(?,?,?,?,?)",
                          (row, position, x.field, json.dumps(x.allowed, ensure_ascii=False),
                           x.question))
            for order, e in enumerate(faq.evidence):
                evidence = c.execute(
                    "INSERT INTO evidence(document_version_id,document,page_locator,quote_exact,"
                    "quote_hash,url) VALUES(?,?,?,?,?,?)",
                    (self._document_version(c, e.document), e.document, e.locator, e.quote,
                     _sha(e.document, e.locator, e.quote), e.url)).lastrowid
                c.execute("INSERT INTO faq_references(faq_version_id,evidence_id,display_order) "
                          "VALUES(?,?,?)", (row, evidence, order))
            self._audit(c, author or "system", "new_version", "faq", faq.faq_id)
            faq_status.refresh(c, [faq.faq_id])
        return faq.version

    # ----- read-only views for the checks of what an automatic job did -----

    def audit_since(self, at: str) -> list[tuple[str, str, str, str, str]]:
        """(at, actor, action, entity, entity id) of everything recorded from this ISO time on."""
        with self._db.transaction() as c:
            return c.execute("SELECT at,actor,action,entity,entity_id FROM audit_events WHERE at>=? ORDER BY id", (at,)).fetchall()

    def versions_by(self, author: str) -> list[dict]:
        """Every version written by this author, with its evidence and what people decided about it."""
        with self._db.transaction() as c:
            rows = c.execute("SELECT id,faq_id,version,answer_exact FROM faq_versions WHERE author=? ORDER BY id", (author,)).fetchall()
            found = []
            for row, faq_id, version, answer in rows:
                evidence = c.execute("SELECT e.document,e.page_locator,e.quote_exact FROM faq_references r "
                                     "JOIN evidence e ON e.id=r.evidence_id WHERE r.faq_version_id=? ORDER BY r.display_order",
                                     (row,)).fetchall()
                reviews = c.execute("SELECT reviewer,decision FROM reviews WHERE faq_version_id=?", (row,)).fetchall()
                released = c.execute("SELECT 1 FROM release_items WHERE faq_version_id=?", (row,)).fetchone() is not None
                found.append({"faq_id": faq_id, "version": version, "answer": answer, "evidence": evidence,
                              "reviews": reviews, "released": released})
        return found

    def findings_count(self, faq_id: str, version: int) -> int:
        """Observations on this version or a later one (a new version of the same FAQ carries the review forward)."""
        with self._db.transaction() as c:
            return c.execute("SELECT COUNT(*) FROM ai_findings WHERE faq_id=? AND version>=?", (faq_id, version)).fetchone()[0]

    def _row(self, c, faq_id: str, version: int):
        row = c.execute("SELECT id,author FROM faq_versions WHERE faq_id=? AND version=?",
                        (faq_id, version)).fetchone()
        if not row:
            raise ValueError(f"unknown version {faq_id} v{version}")
        return row

    def review(self, faq_id: str, version: int, reviewer: str, decision: str,
               comment: str = "") -> None:
        """A second person approves or returns a version. Authors cannot review themselves."""
        with self._db.transaction() as c:
            row, author = self._row(c, faq_id, version)
            if not reviewer.strip() or reviewer.strip().casefold() == author.strip().casefold():
                raise PublicationRefused(f"{faq_id}: the reviewer must be a different person")
            c.execute("INSERT INTO reviews(faq_version_id,reviewer,decision,comment,at) "
                      "VALUES(?,?,?,?,?)", (row, reviewer, decision, comment, _now()))
            self._audit(c, reviewer, decision, "faq", f"{faq_id} v{version}")
            faq_status.refresh(c, [faq_id])

    # ----- the AI reviewer's findings and who looked at the evidence (D-19) -----

    def add_findings(self, faq_id: str, version: int, findings: list[dict], source: str = "faq-reviewer") -> int:
        """Keep what the AI reviewer found in one version. The same observation is not kept twice."""
        added = 0
        with self._db.transaction() as c:
            self._row(c, faq_id, version)
            known = {r[0] for r in c.execute("SELECT problem FROM ai_findings WHERE faq_id=? AND version=?",
                                             (faq_id, version))}
            for f in findings:
                problem = (f.get("problem") or "").strip()
                if f.get("severity") in ("high", "medium", "low") and problem and problem not in known:
                    c.execute("INSERT INTO ai_findings(faq_id,version,severity,kind,problem,look_at,source,at) "
                              "VALUES(?,?,?,?,?,?,?,?)", (faq_id, version, f["severity"], f.get("type", ""), problem,
                                                           f.get("look_at", ""), source, _now()))
                    known.add(problem)
                    added += 1
        return added

    def findings(self, faq_id: str, version: int) -> list[dict]:
        with self._db.transaction() as c:
            rows = c.execute("SELECT id,severity,kind,problem,look_at,source,resolved_by,resolved_at,resolution "
                             "FROM ai_findings WHERE faq_id=? AND version=? ORDER BY "
                             "CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id", (faq_id, version)).fetchall()
        keys = ("id", "severity", "kind", "problem", "look_at", "source", "resolved_by", "resolved_at", "resolution")
        return [dict(zip(keys, r)) for r in rows]

    def resolve_finding(self, finding_id: int, by: str, resolution: str) -> bool:
        """A person answers an observation: fixed, or why it is not a problem. False when it does not exist."""
        with self._db.transaction() as c:
            row = c.execute("SELECT faq_id,version FROM ai_findings WHERE id=?", (finding_id,)).fetchone()
            if not row:
                return False
            c.execute("UPDATE ai_findings SET resolved_by=?, resolved_at=?, resolution=? WHERE id=?",
                      (by, _now(), resolution, finding_id))
            self._audit(c, by, "resolve_finding", "faq", f"{row[0]} v{row[1]}")
        return True

    def open_evidence(self, faq_id: str, version: int, viewer: str) -> None:
        """Record that a person opened the evidence of this version (once per person and version)."""
        with self._db.transaction() as c:
            self._row(c, faq_id, version)
            c.execute("INSERT OR IGNORE INTO evidence_views(faq_id,version,viewer,at) VALUES(?,?,?,?)",
                      (faq_id, version, viewer.strip(), _now()))

    def evidence_opened(self, faq_id: str, version: int, viewer: str) -> bool:
        with self._db.transaction() as c:
            return c.execute("SELECT 1 FROM evidence_views WHERE faq_id=? AND version=? AND viewer=? COLLATE NOCASE",
                             (faq_id, version, viewer.strip())).fetchone() is not None

    def queue(self, number: int = 1, size: int = 25) -> dict:
        """The AI drafts waiting for a person, those with the most serious unresolved observations first."""
        with self._db.transaction() as c:
            total = c.execute("SELECT COUNT(*) FROM faq_status WHERE stage='ai_draft'").fetchone()[0]
            rows = c.execute(
                "SELECT s.faq_id, s.category_code, s.category, s.question, s.version, "
                "COALESCE(SUM(f.severity='high' AND f.resolved_at=''),0), "
                "COALESCE(SUM(f.severity='medium' AND f.resolved_at=''),0), "
                "COALESCE(SUM(f.severity='low' AND f.resolved_at=''),0), COUNT(f.id) "
                "FROM faq_status s LEFT JOIN ai_findings f ON f.faq_id=s.faq_id AND f.version=s.version "
                "WHERE s.stage='ai_draft' GROUP BY s.faq_id ORDER BY 6 DESC, 7 DESC, 8 DESC, s.faq_id LIMIT ? OFFSET ?",
                (size, (number - 1) * size)).fetchall()
        keys = ("faq_id", "category_code", "category", "question", "version", "high", "medium", "low", "findings")
        return {"rows": [dict(zip(keys, r)) for r in rows], "total": total, "page": number, "size": size}

    def unresolved_high(self, faq_id: str, version: int) -> int:
        with self._db.transaction() as c:
            return c.execute("SELECT COUNT(*) FROM ai_findings WHERE faq_id=? AND version=? AND severity='high' "
                             "AND resolved_at=''", (faq_id, version)).fetchone()[0]

    # ----- release and holds -----

    def _approved(self, c, row: int) -> str:
        """The reviewer whose latest decision on this version is approval, else ''."""
        last = c.execute("SELECT reviewer,decision FROM reviews WHERE faq_version_id=? "
                         "ORDER BY id DESC LIMIT 1", (row,)).fetchone()
        return last[0] if last and last[1] == "approve" else ""

    def _load(self, c, row: int, status: str) -> FaqVersion:
        faq_id, version, answer, since, until, digest, spoken, key = c.execute(
            "SELECT faq_id,version,answer_exact,effective_from,effective_to,content_hash,answer_spoken,answer_key "
            "FROM faq_versions WHERE id=?", (row,)).fetchone()
        verified = bool(self._approved(c, row))  # approval covers the quoted evidence
        evidence = tuple(Evidence(d, loc, q, verified, url) for d, loc, q, url in c.execute(
            "SELECT e.document,e.page_locator,e.quote_exact,e.url FROM faq_references r "
            "JOIN evidence e ON e.id=r.evidence_id WHERE r.faq_version_id=? "
            "ORDER BY r.display_order", (row,)))
        conditions = tuple(Condition(f, tuple(json.loads(a)), q) for f, a, q in c.execute(
            "SELECT field,allowed,clarify_question FROM faq_conditions WHERE faq_version_id=? "
            "ORDER BY position", (row,)))
        return FaqVersion(faq_id, version, answer, evidence, status,
                          date.fromisoformat(since) if since else date.min,
                          date.fromisoformat(until) if until else None, conditions, digest, spoken, key)

    def _released(self, c) -> dict[str, int]:
        return dict(c.execute(
            "SELECT v.faq_id, v.id FROM release_items i JOIN faq_versions v ON v.id=i.faq_version_id "
            "WHERE i.release_id=(SELECT MAX(id) FROM releases)"))

    def _check(self, c, row: int, faq_id: str, author: str) -> None:
        reviewer = self._approved(c, row)
        problems = publication_problems(self._load(c, row, "published"),
                                        Authorship(author, reviewer))
        if c.execute(
                "SELECT 1 FROM faq_references r JOIN evidence e ON e.id=r.evidence_id "
                "LEFT JOIN document_versions d ON d.id=e.document_version_id "
                "WHERE r.faq_version_id=? AND COALESCE(d.status,'')<>'current'", (row,)).fetchone():
            problems.append("evidence must come from a registered document marked current")
        if problems:
            raise PublicationRefused(f"{faq_id}: {'; '.join(problems)}")

    def _write_release(self, c, items: dict[str, int], by: str, note: str) -> int:
        before = self._released(c)
        release = c.execute("INSERT INTO releases(at,released_by,note) VALUES(?,?,?)",
                            (_now(), by, note)).lastrowid
        c.executemany("INSERT INTO release_items VALUES(?,?)",
                      [(release, row) for row in items.values()])
        self._audit(c, by, "release", "release", str(release))
        faq_status.refresh(c, [f for f in {*before, *items} if before.get(f) != items.get(f)])
        return release

    def release(self, versions: list[tuple[str, int]], by: str, remove: tuple[str, ...] = (),
                note: str = "") -> int:
        """Publish a set atomically on top of the current release. All checks or nothing."""
        if not by.strip():
            raise PublicationRefused("a release needs the name of the person who orders it")
        with self._db.transaction() as c:
            items = self._released(c)
            for faq_id, version in versions:
                row, author = self._row(c, faq_id, version)
                self._check(c, row, faq_id, author)
                items[faq_id] = row
            for faq_id in remove:
                items.pop(faq_id, None)
            return self._write_release(c, items, by, note)

    def pending_release(self) -> list[tuple[str, int]]:
        """Latest versions that are approved but not in the current release."""
        with self._db.transaction() as c:
            released = set(self._released(c).values())
            rows = c.execute("SELECT id,faq_id,version FROM faq_versions v WHERE version="
                             "(SELECT MAX(version) FROM faq_versions w WHERE w.faq_id=v.faq_id)").fetchall()
            return [(f, v) for row, f, v in rows if row not in released and self._approved(c, row)]

    def rollback_release(self, by: str) -> int:
        """Make a new release with the content of the one before the latest."""
        with self._db.transaction() as c:
            ids = [r[0] for r in c.execute("SELECT id FROM releases ORDER BY id DESC LIMIT 2")]
            if len(ids) < 2:
                raise PublicationRefused("there is no earlier release")
            rows = c.execute("SELECT v.faq_id,v.id,v.author FROM release_items i JOIN faq_versions v "
                             "ON v.id=i.faq_version_id WHERE i.release_id=?", (ids[1],)).fetchall()
            for faq_id, row, author in rows:
                self._check(c, row, faq_id, author)
            return self._write_release(c, {f: row for f, row, _ in rows}, by,
                                       f"rollback to release {ids[1]}")

    def _hold(self, c, faq_id: str, reason: str, by: str) -> None:
        c.execute("INSERT INTO holds(faq_id,reason,held_by,at) VALUES(?,?,?,?)",
                  (faq_id, reason, by, _now()))
        self._audit(c, by, f"hold:{reason}", "faq", faq_id)
        faq_status.refresh(c, [faq_id])

    def hold(self, faq_id: str, reason: str, by: str) -> None:
        with self._db.transaction() as c:
            self._hold(c, faq_id, reason, by)

    def lift(self, faq_id: str, by: str) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE holds SET lifted_at=?, lifted_by=? WHERE faq_id=? AND lifted_at=''",
                      (_now(), by, faq_id))
            self._audit(c, by, "lift", "faq", faq_id)
            faq_status.refresh(c, [faq_id])

    # ----- reading -----

    def current(self, faq_id: str, preview: bool = False) -> FaqVersion | None:
        with self._db.transaction() as c:
            held = c.execute("SELECT reason FROM holds WHERE faq_id=? AND lifted_at='' "
                             "ORDER BY id DESC LIMIT 1", (faq_id,)).fetchone()
            row = self._released(c).get(faq_id)
            if row:
                return self._load(c, row, held[0] if held else "published")
            earlier = c.execute(
                "SELECT v.id FROM release_items i JOIN faq_versions v ON v.id=i.faq_version_id "
                "WHERE v.faq_id=? ORDER BY i.release_id DESC LIMIT 1", (faq_id,)).fetchone()
            if earlier:
                return self._load(c, earlier[0], "withdrawn")
            if preview and not held:
                draft = c.execute("SELECT id,author FROM faq_versions WHERE faq_id=? ORDER BY version DESC "
                                  "LIMIT 1", (faq_id,)).fetchone()
                if draft and draft[1] not in HIDDEN_AUTHORS:
                    return self._load(c, draft[0], PREVIEW_STATUS)
        return None

    def searchable(self, preview: bool = False) -> list[SearchEntry]:
        with self._db.transaction() as c:
            items = c.execute(
                "SELECT i.id,i.topic_id,i.aspect,i.subject,(SELECT question FROM faq_versions v "
                "WHERE v.faq_id=i.id ORDER BY version DESC LIMIT 1) FROM faq_items i ORDER BY i.rowid"
            ).fetchall()
            aliases: dict[str, list[str]] = {}
            for faq_id, text in c.execute("SELECT faq_id,text FROM phrasings ORDER BY id"):
                aliases.setdefault(faq_id, []).append(text)
        return [SearchEntry(i, question, tuple(aliases.get(i, ())), topic, aspect, subject)
                for i, topic, aspect, subject, question in items
                if question and self.current(i, preview)]

    def topics(self) -> list[Topic]:
        with self._db.transaction() as c:
            rows = c.execute("SELECT id,label,keywords FROM topics ORDER BY rowid").fetchall()
        return [Topic(i, label, tuple(json.loads(k))) for i, label, k in rows]

    def review_items(self) -> list[dict]:
        """The latest version of every FAQ that has content, as plain data for checking."""
        with self._db.transaction() as c:
            items = []
            for row, faq_id, version, question in c.execute(
                    "SELECT id,faq_id,version,question FROM faq_versions v WHERE version="
                    "(SELECT MAX(version) FROM faq_versions w WHERE w.faq_id=v.faq_id) "
                    "ORDER BY id").fetchall():
                faq = self._load(c, row, PREVIEW_STATUS)
                documents = [r[0] for r in c.execute(
                    "SELECT d.document_id FROM faq_references r JOIN evidence e ON e.id=r.evidence_id "
                    "LEFT JOIN document_versions d ON d.id=e.document_version_id "
                    "WHERE r.faq_version_id=? ORDER BY r.display_order", (row,))]
                items.append({
                    "faq_id": faq_id, "version": version, "question": question, "answer": faq.answer,
                    "spoken": faq.spoken, "key": faq.key,
                    "applies_when": [f"{x.field} in {list(x.allowed)}" for x in faq.conditions],
                    "evidence": [{"document_id": d or "", "locator": e.locator, "quote": e.quote}
                                 for d, e in zip(documents, faq.evidence)]})
        return items

    # ----- sections and relations (derived; never answers or evidence) -----

    def tags(self, faq_id: str) -> tuple[str, str, str]:
        """(topic, aspect, subject) of an item; empty ones when it is new."""
        with self._db.transaction() as c:
            row = c.execute("SELECT topic_id,aspect,subject FROM faq_items WHERE id=?",
                            (faq_id,)).fetchone()
        return tuple(row) if row else ("", "", "self")

    def add_drafted_phrasings(self, pairs: list[tuple[str, str]]) -> int:
        """Ways of asking written by an assistant, (faq id, text); marked as drafts, not as a person's."""
        with self._db.transaction() as c:
            added = sum(c.execute("INSERT OR IGNORE INTO phrasings(faq_id,text,source) VALUES(?,?,'ai_draft')",
                                  pair).rowcount for pair in pairs)
            if added:  # recorded, so that a running bot notices and searches the new wordings
                self._audit(c, "AI", "add_phrasings", "phrasings", str(added))
            return added

    def remove_drafted_phrasings(self, pairs: list[tuple[str, str]]) -> int:
        """Undo of add_drafted_phrasings; what a person wrote or confirmed stays."""
        with self._db.transaction() as c:
            removed = sum(c.execute("DELETE FROM phrasings WHERE faq_id=? AND text=? AND source='ai_draft' "
                                    "AND confirmed_by=''", pair).rowcount for pair in pairs)
            if removed:
                self._audit(c, "AI", "remove_phrasings", "phrasings", str(removed))
            return removed

    def phrasings(self) -> dict[str, list[str]]:
        with self._db.transaction() as c:
            found: dict[str, list[str]] = {}
            for faq_id, text in c.execute("SELECT faq_id,text FROM phrasings ORDER BY id"):
                found.setdefault(faq_id, []).append(text)
        return found

    def current_documents(self) -> set[str]:
        """Titles a release accepts: the newest registered version is marked current."""
        with self._db.transaction() as c:
            return {title for title, status in c.execute(
                "SELECT d.title, v.status FROM documents d JOIN document_versions v ON v.document_id=d.id "
                "WHERE v.id=(SELECT MAX(id) FROM document_versions w WHERE w.document_id=d.id)")
                if status == "current"}

    def documents(self) -> list[tuple[str, str]]:
        with self._db.transaction() as c:
            return c.execute("SELECT id,title FROM documents ORDER BY id").fetchall()

    def set_document_kind(self, document_id: str, kind: str) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE documents SET doc_type=? WHERE id=?", (kind, document_id))

    def set_category(self, faq_id: str, topic: str, aspect: str, subject: str) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE faq_items SET topic_id=?, aspect=?, subject=? WHERE id=?",
                      (topic, aspect, subject, faq_id))

    def replace_sections(self, document_id: str, sections: dict[str, str]) -> None:
        with self._db.transaction() as c:
            version = self._document_version(c, document_id)
            c.execute("DELETE FROM sections WHERE document_version_id=?", (version,))
            c.executemany("INSERT INTO sections(document_version_id,number,text) VALUES(?,?,?)",
                          [(version, number, text) for number, text in sections.items()])

    def replace_edges(self, src_type: str, relation: str, dst_type: str,
                      pairs: list[tuple[str, str]]) -> None:
        """Rebuild what a program derived. Edges drafted or confirmed by others are kept."""
        with self._db.transaction() as c:
            c.execute("DELETE FROM edges WHERE src_type=? AND relation=? AND dst_type=? "
                      "AND origin='program'", (src_type, relation, dst_type))
            c.executemany(
                "INSERT OR IGNORE INTO edges(src_type,src_id,relation,dst_type,dst_id,origin,rank) "
                "VALUES(?,?,?,?,?,'program',?)",
                [(src_type, s, relation, dst_type, d, rank) for rank, (s, d) in enumerate(pairs)])

    def add_edges(self, src_type: str, relation: str, dst_type: str, pairs: list[tuple[str, str]],
                  origin: str) -> None:
        """Edges drafted by an assistant or made by a person; rebuilding keeps them."""
        with self._db.transaction() as c:
            c.executemany(
                "INSERT OR REPLACE INTO edges(src_type,src_id,relation,dst_type,dst_id,origin,rank) "
                "VALUES(?,?,?,?,?,?,?)",
                [(src_type, s, relation, dst_type, d, origin, rank)
                 for rank, (s, d) in enumerate(pairs)])

    def citations(self) -> dict[str, list[tuple[str, str]]]:
        """faq_id -> (document id, locator) of the evidence of its latest version."""
        with self._db.transaction() as c:
            rows = c.execute(
                "SELECT v.faq_id, d.document_id, e.page_locator FROM faq_versions v "
                "JOIN faq_references r ON r.faq_version_id=v.id JOIN evidence e ON e.id=r.evidence_id "
                "JOIN document_versions d ON d.id=e.document_version_id WHERE v.version="
                "(SELECT MAX(version) FROM faq_versions w WHERE w.faq_id=v.faq_id)").fetchall()
        found: dict[str, list[tuple[str, str]]] = {}
        for faq_id, document, locator in rows:
            found.setdefault(faq_id, []).append((document, locator))
        return found

    def related(self, faq_id: str) -> list[str]:
        with self._db.transaction() as c:
            return [r[0] for r in c.execute(
                "SELECT dst_id FROM edges WHERE src_type='faq' AND src_id=? AND relation='related' "
                "ORDER BY confirmed_by='', origin='program', rank", (faq_id,))]

    def impact(self, document_id: str, number: str) -> list[tuple[str, str]]:
        """FAQ affected if a section changes: citing it, or citing a section that refers to it."""
        target = f"{document_id}:{number}"
        with self._db.transaction() as c:
            direct = {r[0] for r in c.execute(
                "SELECT src_id FROM edges WHERE src_type='faq' AND relation='cites' AND dst_id=?",
                (target,))}
            through = {faq: source.split(":", 1)[1] for faq, source in c.execute(
                "SELECT f.src_id, s.src_id FROM edges s JOIN edges f ON f.dst_id=s.src_id "
                "WHERE s.src_type='section' AND s.relation='refers_to' AND s.dst_id=? "
                "AND f.src_type='faq' AND f.relation='cites'", (target,))}
        return sorted([(f, "อ้างโดยตรง") for f in direct]
                      + [(f, f"ผ่านมาตรา {n}") for f, n in through.items() if f not in direct])

    # ----- editing by staff -----

    def categories(self) -> list[tuple[str, str]]:
        with self._db.transaction() as c:
            return c.execute("SELECT code,name FROM categories ORDER BY code").fetchall()

    def new_code(self, category: str) -> str:
        """The next free code of a category; staff additions start at 901."""
        with self._db.transaction() as c:
            used = [r[0] for r in c.execute("SELECT id FROM faq_items WHERE id LIKE ?", (f"{category}-%",))]
        numbers = [int(i.rsplit("-", 1)[1]) for i in used if i.rsplit("-", 1)[1].isdigit()]
        return f"{category}-{max([900, *numbers]) + 1:03d}"

    def set_phrasings(self, faq_id: str, texts: tuple[str, ...], by: str) -> None:
        """Make the other ways of asking exactly these; the ones kept keep their origin."""
        with self._db.transaction() as c:
            have = {r[0] for r in c.execute("SELECT text FROM phrasings WHERE faq_id=?", (faq_id,))}
            for text in have - set(texts):
                c.execute("DELETE FROM phrasings WHERE faq_id=? AND text=?", (faq_id, text))
            for text in texts:
                if text not in have:
                    c.execute("INSERT INTO phrasings(faq_id,text,source) VALUES(?,?,?)", (faq_id, text, "expert"))
            self._audit(c, by, "edit", "faq", faq_id)
            faq_status.refresh(c, [faq_id])

    def detail(self, faq_id: str) -> dict | None:
        """One item as an editor sees it: the newest version, released or not."""
        with self._db.transaction() as c:
            row = faq_status.row(c, faq_id)
            if not row:
                return None
            code, priority = c.execute("SELECT category_code,priority FROM faq_items WHERE id=?",
                                       (faq_id,)).fetchone()
            latest = c.execute("SELECT id,author FROM faq_versions WHERE faq_id=? ORDER BY version DESC "
                               "LIMIT 1", (faq_id,)).fetchone()
            faq = self._load(c, latest[0], PREVIEW_STATUS) if latest else None
            reviewed = c.execute("SELECT reviewer,decision FROM reviews WHERE faq_version_id=? "
                                 "ORDER BY id DESC LIMIT 1", (latest[0],)).fetchone() if latest else None
            phrasings = [r[0] for r in c.execute("SELECT text FROM phrasings WHERE faq_id=? ORDER BY id", (faq_id,))]
            released = c.execute(
                "SELECT 1 FROM faq_versions v WHERE v.faq_id=? AND EXISTS (SELECT 1 FROM release_items i "
                "WHERE i.release_id=(SELECT MAX(id) FROM releases) AND i.faq_version_id=v.id)", (faq_id,)).fetchone()
        return {"faq_id": faq_id, "question": row["question"], "category": row["category"],
                "category_code": code, "priority": priority, "stage": row["stage"],
                "serving": row["serving"], "released_before": bool(released),
                "author": latest[1] if latest else "", "reviewer": reviewed[0] if reviewed else "",
                "phrasings": phrasings, "faq": faq}

    def document_list(self) -> list[dict]:
        with self._db.transaction() as c:
            return [{"id": i, "title": t, "status": s} for i, t, s in c.execute(
                "SELECT d.id,d.title,v.status FROM documents d JOIN document_versions v ON v.document_id=d.id "
                "WHERE v.id=(SELECT MAX(id) FROM document_versions w WHERE w.document_id=d.id) "
                "ORDER BY d.title")]

    def change_token(self) -> int:
        """Grows with every recorded change, so that a running service can notice it."""
        with self._db.transaction() as c:
            return c.execute("SELECT COALESCE(MAX(id),0) FROM audit_events").fetchone()[0]

    def set_backlog_status(self, faq_id: str, status: str) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE faq_items SET backlog_status=? WHERE id=?", (status, faq_id))
            faq_status.refresh(c, [faq_id])

    def listing(self) -> list[dict]:
        """Every FAQ with the stage it is in (the whole read model; a screen should use page())."""
        with self._db.transaction() as c:
            return faq_status.everything(c)

    def page(self, q: str = "", stage: str = "", category: str = "", number: int = 1, size: int = 25) -> dict:
        """One page of the list, filtered and counted by the database."""
        with self._db.transaction() as c:
            return faq_status.page(c, q, stage, category, number, size)

    def counts(self) -> dict[str, int]:
        with self._db.transaction() as c:
            result = {name: c.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                      for name in ("documents", "faq_items", "faq_versions", "evidence", "releases")}
            result["released"] = len(self._released(c))
            result["backlog"] = c.execute(
                "SELECT COUNT(*) FROM faq_items WHERE id NOT IN (SELECT faq_id FROM faq_versions)").fetchone()[0]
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

    def related(self, faq_id: str) -> list[str]:
        return self._base.related(faq_id)

    def change_token(self) -> int:
        return self._base.change_token()
