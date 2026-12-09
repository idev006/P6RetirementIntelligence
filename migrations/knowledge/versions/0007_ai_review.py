"""D-19: what the AI reviewer found in a version, how a person answered it, and who opened the evidence.

ai_findings   one row per observation of the AI reviewer (severity high|medium|low) on one version of a FAQ.
              Resolved by a person with a short note: "fixed", or why it is not a problem.
evidence_views  a person who opened the evidence of one version (one row per person and version):
              approving an AI draft needs it.
Neither table is part of the approved content: they decide only whether an approval may be given.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE ai_findings(
        id INTEGER PRIMARY KEY, faq_id TEXT NOT NULL, version INTEGER NOT NULL, severity TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT '', problem TEXT NOT NULL, look_at TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT 'faq-reviewer', at TEXT NOT NULL,
        resolved_by TEXT NOT NULL DEFAULT '', resolved_at TEXT NOT NULL DEFAULT '', resolution TEXT NOT NULL DEFAULT '')""")
    op.execute("CREATE INDEX ai_findings_version ON ai_findings(faq_id, version)")
    op.execute("CREATE INDEX ai_findings_open ON ai_findings(severity) WHERE resolved_at=''")
    op.execute("""CREATE TABLE evidence_views(
        faq_id TEXT NOT NULL, version INTEGER NOT NULL, viewer TEXT NOT NULL, at TEXT NOT NULL,
        PRIMARY KEY (faq_id, version, viewer)) WITHOUT ROWID""")


def downgrade() -> None:
    op.execute("DROP TABLE evidence_views")
    op.execute("DROP TABLE ai_findings")
