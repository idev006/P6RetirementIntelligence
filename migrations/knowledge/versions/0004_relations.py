"""Knowledge relations (approved 2026-12-08): law sections and a single table of edges.

Edges say who made them: a program (reproducible from the text), an AI draft, or a person.
They guide navigation and impact reports; they are never answers or evidence.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE sections(id INTEGER PRIMARY KEY,
        document_version_id INTEGER NOT NULL REFERENCES document_versions(id),
        number TEXT NOT NULL, text TEXT NOT NULL, UNIQUE(document_version_id, number))""")
    op.execute("""CREATE TABLE edges(src_type TEXT NOT NULL, src_id TEXT NOT NULL,
        relation TEXT NOT NULL, dst_type TEXT NOT NULL, dst_id TEXT NOT NULL,
        origin TEXT NOT NULL CHECK(origin IN ('program','ai_draft','person')),
        confirmed_by TEXT NOT NULL DEFAULT '', rank INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(src_type, src_id, relation, dst_type, dst_id))""")
    op.execute("CREATE INDEX edges_to ON edges(dst_type, dst_id)")


def downgrade() -> None:
    raise NotImplementedError("restore the backup taken before the upgrade")
