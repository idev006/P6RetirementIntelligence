"""Voice (docs/design/VOICE.md): a spoken version written by the expert, and audio assets.

An asset is keyed by the voice and the words it says, so changed text never reuses old audio.
It is served only after a person has listened and approved it.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE faq_versions ADD COLUMN answer_spoken TEXT NOT NULL DEFAULT ''")
    op.execute("""CREATE TABLE audio_assets(key TEXT PRIMARY KEY, text TEXT NOT NULL,
        voice TEXT NOT NULL, file TEXT NOT NULL UNIQUE, duration_ms INTEGER NOT NULL,
        sha256 TEXT NOT NULL, created TEXT NOT NULL, approved_by TEXT NOT NULL DEFAULT '',
        approved_at TEXT NOT NULL DEFAULT '')""")


def downgrade() -> None:
    raise NotImplementedError("restore the backup taken before the upgrade")
