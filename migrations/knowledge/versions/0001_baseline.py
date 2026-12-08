"""Baseline: the schema of commit 9641095, so that existing databases can be stamped."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = depends_on = None

STATEMENTS = (
    """CREATE TABLE documents(id TEXT PRIMARY KEY, title TEXT NOT NULL,
       issuer TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE document_versions(id INTEGER PRIMARY KEY,
       document_id TEXT NOT NULL REFERENCES documents(id), sha256 TEXT NOT NULL,
       object_key TEXT NOT NULL, retrieved TEXT NOT NULL DEFAULT '',
       status TEXT NOT NULL DEFAULT 'unreviewed', UNIQUE(document_id, sha256))""",
    """CREATE TABLE faq_items(id TEXT PRIMARY KEY, category TEXT NOT NULL,
       priority INTEGER NOT NULL DEFAULT 2)""",
    """CREATE TABLE faq_versions(id INTEGER PRIMARY KEY,
       faq_id TEXT NOT NULL REFERENCES faq_items(id), version INTEGER NOT NULL,
       question TEXT NOT NULL, answer_exact TEXT NOT NULL DEFAULT '',
       applicability TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL,
       effective_from TEXT NOT NULL DEFAULT '', effective_to TEXT NOT NULL DEFAULT '',
       author TEXT NOT NULL DEFAULT '', reviewer TEXT NOT NULL DEFAULT '',
       content_hash TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(faq_id, version))""",
    """CREATE TABLE document_evidence(id INTEGER PRIMARY KEY,
       document TEXT NOT NULL, quote_exact TEXT NOT NULL, page_locator TEXT NOT NULL,
       url TEXT NOT NULL DEFAULT '', verified_by TEXT NOT NULL DEFAULT '',
       verified_at TEXT NOT NULL DEFAULT '', hash TEXT NOT NULL)""",
    """CREATE TABLE faq_references(
       faq_version_id INTEGER NOT NULL REFERENCES faq_versions(id),
       evidence_id INTEGER NOT NULL REFERENCES document_evidence(id),
       display_order INTEGER NOT NULL, PRIMARY KEY(faq_version_id, display_order))""",
    """CREATE TABLE faq_search_metadata(faq_id TEXT PRIMARY KEY REFERENCES faq_items(id),
       aliases TEXT NOT NULL DEFAULT '[]', topic TEXT NOT NULL DEFAULT '',
       aspect TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL DEFAULT 'self')""",
    "CREATE TABLE topics(id TEXT PRIMARY KEY, label TEXT NOT NULL, keywords TEXT NOT NULL)",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("restore the backup taken before the upgrade")
