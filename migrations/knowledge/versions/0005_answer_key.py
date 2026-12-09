"""Key sentences of an answer (approved 2026-12-09): shown first, the whole text one tap away.

They are a verbatim part of answer_exact and belong to the version, so a reviewer signs off both.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE faq_versions ADD COLUMN answer_key TEXT NOT NULL DEFAULT ''")
