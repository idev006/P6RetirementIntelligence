"""The FAQ list as a read model: one row per FAQ, paged and counted by the database.

Why it exists: a list screen must not do work in proportion to the number of FAQs. The stage of a
FAQ comes from several tables (versions, reviews, releases, holds); computing it for every FAQ on
every page is the cost this table removes. A page is now an index range read, and each count is a
GROUP BY answered from a covering index. The rule that decides a stage stays in
domain.publication.stage: this module only gathers its inputs, in a fixed number of queries.

The table is rebuilt from the content tables, so it can be thrown away. Every write that can change
a row refreshes it inside the same transaction (see KnowledgeBase).
"""

from __future__ import annotations

import math

from p6ri.domain.publication import stage as stage_of

CHUNK = 500  # ids per query: well under SQLite's variable limit, and each IN list is an index probe
COLUMNS = "faq_id,category,category_code,priority,question,version,stage,serving"
SEARCH_MIN = 3  # the trigram index answers words of three characters or more; shorter ones scan


def _marks(n: int) -> str:
    return ",".join("?" * n)


def _like(word: str) -> str:
    """A word as a LIKE pattern that matches it anywhere, % and _ taken literally."""
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def compute(c, ids: list[str]) -> list[tuple]:
    """(row, search text) for these FAQs. A fixed number of queries per chunk, each reached through an index."""
    rows: list[tuple] = []
    for start in range(0, len(ids), CHUNK):
        rows += _compute(c, ids[start:start + CHUNK])
    return rows


def _compute(c, ids: list[str]) -> list[tuple]:
    marks = _marks(len(ids))
    items = c.execute(
        "SELECT i.id,g.name,i.category_code,i.priority,i.question_draft,i.backlog_status,i.rowid "
        f"FROM faq_items i JOIN categories g ON g.code=i.category_code WHERE i.id IN ({marks})", ids).fetchall()
    latest = {r[0]: r[1:] for r in c.execute(
        "SELECT v.faq_id,v.id,v.version,v.question,v.author FROM faq_versions v "
        f"WHERE v.faq_id IN ({marks}) AND v.version=(SELECT MAX(w.version) FROM faq_versions w "
        "WHERE w.faq_id=v.faq_id)", ids)}
    version_ids = [row[0] for row in latest.values()]
    decision = dict(c.execute(
        "SELECT r.faq_version_id,r.decision FROM reviews r WHERE r.id IN "
        f"(SELECT MAX(x.id) FROM reviews x WHERE x.faq_version_id IN ({_marks(len(version_ids))}) "
        "GROUP BY x.faq_version_id)", version_ids)) if version_ids else {}
    release = c.execute("SELECT MAX(id) FROM releases").fetchone()[0]
    released = dict(c.execute(
        f"SELECT v.faq_id,v.id FROM faq_versions v WHERE v.faq_id IN ({marks}) AND EXISTS "
        "(SELECT 1 FROM release_items i WHERE i.release_id=? AND i.faq_version_id=v.id)",
        [*ids, release])) if release else {}
    ever = {r[0] for r in c.execute(
        f"SELECT DISTINCT v.faq_id FROM faq_versions v WHERE v.faq_id IN ({marks}) AND EXISTS "
        "(SELECT 1 FROM release_items i WHERE i.faq_version_id=v.id)", ids)}
    held = {r[0] for r in c.execute(
        f"SELECT faq_id FROM holds WHERE faq_id IN ({marks}) AND lifted_at=''", ids)}
    phrasings: dict[str, list[str]] = {}
    for faq_id, text in c.execute(f"SELECT faq_id,text FROM phrasings WHERE faq_id IN ({marks})", ids):
        phrasings.setdefault(faq_id, []).append(text)
    rows = []
    for faq_id, category, code, priority, draft, backlog, rid in items:
        newest = latest.get(faq_id)  # (version row id, version, question, author)
        question = newest[2] if newest else draft
        current = stage_of(
            has_version=newest is not None, author=newest[3] if newest else "",
            decision=decision.get(newest[0], "") if newest else "",
            released=newest is not None and released.get(faq_id) == newest[0],
            released_before=faq_id in ever and faq_id not in released,
            held=faq_id in held, backlog_status=backlog)
        search = " ".join([faq_id, question, category, *phrasings.get(faq_id, ())]).casefold()
        rows.append(((faq_id, rid, code, category, priority, question, newest[1] if newest else 0, current,
                      int(faq_id in released and faq_id not in held)), search))
    return rows


def refresh(c, ids: list[str]) -> None:
    """Bring these FAQs' rows up to date (a FAQ that no longer exists loses its row)."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return
    for start in range(0, len(ids), CHUNK):
        part = ids[start:start + CHUNK]
        old = [r[0] for r in c.execute(f"SELECT rid FROM faq_status WHERE faq_id IN ({_marks(len(part))})", part)]
        c.executemany("DELETE FROM faq_search WHERE rowid=?", [(rid,) for rid in old])
        c.execute(f"DELETE FROM faq_status WHERE faq_id IN ({_marks(len(part))})", part)
    done = compute(c, ids)
    c.executemany("INSERT INTO faq_status VALUES(?,?,?,?,?,?,?,?,?)", [row for row, _ in done])
    c.executemany("INSERT INTO faq_search(rowid,text) VALUES(?,?)", [(row[1], text) for row, text in done])


def rebuild(c) -> int:
    c.execute("DELETE FROM faq_status")
    c.execute("DELETE FROM faq_search")
    ids = [r[0] for r in c.execute("SELECT id FROM faq_items")]
    refresh(c, ids)
    return len(ids)


def in_step(c) -> bool:
    """Whether the table has a row for every FAQ (cheap: two counts)."""
    return (c.execute("SELECT COUNT(*) FROM faq_status").fetchone()[0]
            == c.execute("SELECT COUNT(*) FROM faq_items").fetchone()[0])


def has_fts(c) -> bool:
    """Whether the search index is an FTS5 trigram table (else a plain table, searched by scan)."""
    row = c.execute("SELECT sql FROM sqlite_master WHERE name='faq_search'").fetchone()
    return bool(row and "fts5" in row[0].lower())


def _word(word: str, fts: bool) -> tuple[str, str]:
    """The condition and parameter that find one word anywhere in the search text.

    MATCH on a quoted phrase uses the trigram index (a rare word is read in well under a millisecond).
    LIKE ... ESCAPE cannot use it (measured: 10 ms against 0.07 ms), so it is kept for what the index
    cannot answer: words shorter than three characters, and an SQLite without FTS5."""
    if fts and len(word) >= SEARCH_MIN:
        return "rid IN (SELECT rowid FROM faq_search WHERE faq_search MATCH ?)", '"' + word.replace('"', '""') + '"'
    return "rid IN (SELECT rowid FROM faq_search WHERE text LIKE ? ESCAPE '\\')", _like(word)


def _where(q: str, stage: str, category: str, skip: str = "", fts: bool = False) -> tuple[str, list]:
    """Filters of a list. `skip` leaves one out, for the counts that say what choosing it would show."""
    clauses, params = [], []
    if category and skip != "category":
        clauses.append("category_code=?")
        params.append(category)
    if stage and skip != "stage":
        clauses.append("stage=?")
        params.append(stage)
    for word in q.casefold().split():  # each word is a lookup in the search index, then to its row
        clause, param = _word(word, fts)
        clauses.append(clause)
        params.append(param)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def queries(q: str, stage: str, category: str, limit: int, offset: int, fts: bool = True) -> dict[str, tuple[str, list]]:
    """The SQL of one list request, by name (also what the benchmark asks SQLite to explain)."""
    where, params = _where(q, stage, category, fts=fts)
    by_stage, by_stage_params = _where(q, stage, category, skip="stage", fts=fts)
    by_kind, by_kind_params = _where(q, stage, category, skip="category", fts=fts)
    return {
        "page": (f"SELECT {COLUMNS} FROM faq_status{where} ORDER BY faq_id LIMIT ? OFFSET ?",
                 [*params, limit, offset]),
        "total": (f"SELECT COUNT(*) FROM faq_status{where}", params),
        "stages": (f"SELECT stage,COUNT(*) FROM faq_status{by_stage} GROUP BY stage", by_stage_params),
        "kinds": (f"SELECT category_code,COUNT(*) FROM faq_status{by_kind} GROUP BY category_code", by_kind_params),
    }


def page(c, q: str = "", stage: str = "", category: str = "", number: int = 1, size: int = 25) -> dict:
    """One page of the list plus the counts that go with it. Work is proportional to the page."""
    fts = has_fts(c)
    total = c.execute(*queries(q, stage, category, 1, 0, fts)["total"]).fetchone()[0]
    number = min(max(number, 1), max(1, math.ceil(total / size)))
    sql = queries(q, stage, category, size, (number - 1) * size, fts)
    keys = COLUMNS.split(",")
    rows = [dict(zip(keys, r)) | {"serving": bool(r[7])} for r in c.execute(*sql["page"])]
    return {"rows": rows, "total": total, "page": number, "size": size,
            "stage_counts": dict(c.execute(*sql["stages"])), "category_counts": dict(c.execute(*sql["kinds"]))}


def row(c, faq_id: str) -> dict | None:
    found = c.execute(f"SELECT {COLUMNS} FROM faq_status WHERE faq_id=?", (faq_id,)).fetchone()
    return dict(zip(COLUMNS.split(","), found)) | {"serving": bool(found[7])} if found else None


def everything(c) -> list[dict]:
    keys = COLUMNS.split(",")
    return [dict(zip(keys, r)) | {"serving": bool(r[7])}
            for r in c.execute(f"SELECT {COLUMNS} FROM faq_status ORDER BY faq_id")]
