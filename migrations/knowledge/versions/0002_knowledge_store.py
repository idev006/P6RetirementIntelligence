"""Approved design docs/design/KNOWLEDGE_STORE.md.

Evidence is tied to a document version, the question backlog is separate from content
versions, and publication is a release (with holds), not a status on a row.
Existing content is copied; nothing that was published is invented.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None

NEW_TABLES = (
    """CREATE TABLE categories(code TEXT PRIMARY KEY, name TEXT NOT NULL,
       owner TEXT NOT NULL DEFAULT '', sort INTEGER NOT NULL DEFAULT 0)""",
    "ALTER TABLE document_versions ADD COLUMN published_on TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE documents ADD COLUMN doc_type TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE documents ADD COLUMN official_url TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE document_versions ADD COLUMN effective_from TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE document_versions ADD COLUMN effective_to TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE document_versions ADD COLUMN text_quality TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE document_versions ADD COLUMN supersedes_id INTEGER",
    """CREATE TABLE faq_items(id TEXT PRIMARY KEY,
       category_code TEXT NOT NULL REFERENCES categories(code), priority INTEGER NOT NULL,
       question_draft TEXT NOT NULL, topic_id TEXT NOT NULL DEFAULT '',
       aspect TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL DEFAULT 'self',
       backlog_status TEXT NOT NULL DEFAULT 'open')""",
    """CREATE TABLE phrasings(id INTEGER PRIMARY KEY, faq_id TEXT NOT NULL REFERENCES faq_items(id),
       text TEXT NOT NULL, source TEXT NOT NULL CHECK(source IN ('ai_draft','expert','user_gap')),
       confirmed_by TEXT NOT NULL DEFAULT '', UNIQUE(faq_id, text))""",
    """CREATE TABLE embeddings(phrasing_id INTEGER NOT NULL REFERENCES phrasings(id),
       model TEXT NOT NULL, revision TEXT NOT NULL, vector BLOB NOT NULL,
       PRIMARY KEY(phrasing_id, model, revision))""",
    """CREATE TABLE faq_versions(id INTEGER PRIMARY KEY, faq_id TEXT NOT NULL REFERENCES faq_items(id),
       version INTEGER NOT NULL, question TEXT NOT NULL,
       answer_exact TEXT NOT NULL CHECK(length(trim(answer_exact)) > 0),
       effective_from TEXT NOT NULL DEFAULT '', effective_to TEXT NOT NULL DEFAULT '',
       content_hash TEXT NOT NULL, author TEXT NOT NULL DEFAULT '', created TEXT NOT NULL,
       UNIQUE(faq_id, version))""",
    """CREATE TABLE faq_conditions(faq_version_id INTEGER NOT NULL REFERENCES faq_versions(id),
       position INTEGER NOT NULL, field TEXT NOT NULL, allowed TEXT NOT NULL,
       clarify_question TEXT NOT NULL, PRIMARY KEY(faq_version_id, position))""",
    """CREATE TABLE evidence(id INTEGER PRIMARY KEY,
       document_version_id INTEGER REFERENCES document_versions(id), document TEXT NOT NULL,
       page_locator TEXT NOT NULL, quote_exact TEXT NOT NULL, quote_hash TEXT NOT NULL,
       url TEXT NOT NULL DEFAULT '', section TEXT NOT NULL DEFAULT '',
       page_pdf INTEGER, page_printed TEXT NOT NULL DEFAULT '',
       method TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE faq_references(faq_version_id INTEGER NOT NULL REFERENCES faq_versions(id),
       evidence_id INTEGER NOT NULL REFERENCES evidence(id), display_order INTEGER NOT NULL,
       role TEXT NOT NULL DEFAULT '', PRIMARY KEY(faq_version_id, display_order))""",
    """CREATE TABLE reviews(id INTEGER PRIMARY KEY,
       faq_version_id INTEGER NOT NULL REFERENCES faq_versions(id), reviewer TEXT NOT NULL,
       decision TEXT NOT NULL CHECK(decision IN ('approve','return')),
       comment TEXT NOT NULL DEFAULT '', at TEXT NOT NULL)""",
    """CREATE TABLE releases(id INTEGER PRIMARY KEY, at TEXT NOT NULL,
       released_by TEXT NOT NULL, note TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE release_items(release_id INTEGER NOT NULL REFERENCES releases(id),
       faq_version_id INTEGER NOT NULL REFERENCES faq_versions(id),
       PRIMARY KEY(release_id, faq_version_id))""",
    """CREATE TABLE holds(id INTEGER PRIMARY KEY, faq_id TEXT NOT NULL REFERENCES faq_items(id),
       reason TEXT NOT NULL CHECK(reason IN ('suspended','disputed')), held_by TEXT NOT NULL,
       at TEXT NOT NULL, lifted_at TEXT NOT NULL DEFAULT '', lifted_by TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE audit_events(id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL,
       action TEXT NOT NULL, entity TEXT NOT NULL, entity_id TEXT NOT NULL)""",
)

# Category code: the part of a question id before "-" (C01-005), else one for trial rows.
_CODE = "CASE WHEN i.id LIKE 'C__-%' THEN substr(i.id,1,3) ELSE 'TRIAL' END"

COPY = (
    f"INSERT INTO categories(code,name) SELECT {_CODE}, MIN(i.category) FROM old_faq_items i GROUP BY 1",
    f"""INSERT INTO faq_items(id,category_code,priority,question_draft,topic_id,aspect,subject) SELECT i.id, {_CODE}, i.priority,
        COALESCE((SELECT question FROM old_faq_versions v WHERE v.faq_id=i.id
                  ORDER BY version DESC LIMIT 1), ''),
        COALESCE(m.topic,''), COALESCE(m.aspect,''), COALESCE(m.subject,'self')
        FROM old_faq_items i LEFT JOIN old_faq_search_metadata m ON m.faq_id=i.id ORDER BY i.rowid""",
    """INSERT OR IGNORE INTO phrasings(faq_id,text,source)
       SELECT m.faq_id, j.value, 'ai_draft' FROM old_faq_search_metadata m, json_each(m.aliases) j""",
    # Rows that were only a question (no answer) stay in the backlog and are not versions.
    """INSERT INTO faq_versions SELECT id,faq_id,version,question,answer_exact,effective_from,
       effective_to,content_hash,author,created FROM old_faq_versions
       WHERE length(trim(answer_exact)) > 0""",
    """INSERT INTO faq_conditions SELECT v.id, j.key, json_extract(j.value,'$[0]'),
       json_extract(j.value,'$[1]'), json_extract(j.value,'$[2]')
       FROM old_faq_versions v, json_each(v.applicability) j WHERE v.id IN (SELECT id FROM faq_versions)""",
    """INSERT INTO evidence(id,document_version_id,document,page_locator,quote_exact,quote_hash,url) SELECT e.id,
       (SELECT d.id FROM document_versions d WHERE e.document LIKE '%กองทุนบำเหน็จบำนาญข้าราชการ%'
        AND d.document_id='gpf-act-2539-revised' ORDER BY d.id DESC LIMIT 1),
       e.document, e.page_locator, e.quote_exact, e.hash, e.url FROM old_document_evidence e""",
    """INSERT INTO faq_references(faq_version_id,evidence_id,display_order) SELECT * FROM old_faq_references
       WHERE faq_version_id IN (SELECT id FROM faq_versions)""",
    # Earlier approvals and publications become reviews and one migration release.
    """INSERT INTO reviews(faq_version_id,reviewer,decision,comment,at)
       SELECT id, reviewer, 'approve', 'migrated', created FROM old_faq_versions
       WHERE status='published' AND reviewer<>''""",
    """INSERT INTO releases(at,released_by,note)
       SELECT MAX(created), 'migration-0002', 'published before the upgrade' FROM old_faq_versions
       WHERE status='published' HAVING COUNT(*) > 0""",
    """INSERT INTO release_items SELECT (SELECT MAX(id) FROM releases), v.id FROM old_faq_versions v
       WHERE v.status='published' AND v.version=(SELECT MAX(version) FROM old_faq_versions w
       WHERE w.faq_id=v.faq_id AND w.status='published')""",
)

OLD = ("faq_items", "faq_versions", "faq_references", "faq_search_metadata", "document_evidence")

APPEND_ONLY = ("faq_versions", "faq_conditions", "evidence", "faq_references", "reviews",
               "releases", "release_items", "audit_events")


def upgrade() -> None:
    for table in OLD:  # free the design's names; old triggers go when the table is dropped
        op.execute(f"ALTER TABLE {table} RENAME TO old_{table}")
    for statement in NEW_TABLES:
        op.execute(statement)
    for statement in COPY:
        op.execute(statement)
    for table in ("faq_references", "document_evidence", "faq_versions", "faq_search_metadata",
                  "faq_items"):
        op.execute(f"DROP TABLE old_{table}")
    for table in APPEND_ONLY:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER {table}_no_{action.lower()} BEFORE {action} ON {table} "
                       "BEGIN SELECT RAISE(ABORT, 'knowledge history is append-only'); END")


def downgrade() -> None:
    raise NotImplementedError("restore the backup taken before the upgrade")
