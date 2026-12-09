"""Read model of the FAQ list, its search index, and the indexes that its queries (and the ones that feed it) use.

faq_status holds, for every FAQ, what a list needs: kind, question, version, stage, serving. It is
narrow on purpose (a page is a range read of small rows). The words to search live in faq_search,
an FTS5 trigram index where the SQLite has it (substring search in Thai needs no word cutting) and
a plain table where it has not (same SQL, a scan). Both are rebuilt from the content tables by the
application and kept up to date in the same transaction as each change; neither is a source of truth.

Indexes, each for a query that would otherwise scan its table:
  faq_status (category_code, faq_id)           a kind's page in code order, no sort
  faq_status (category_code, stage, faq_id)    a kind + stage page, and the stage counts of a kind (covering)
  faq_status (stage, faq_id)                   a stage page, and the stage counts overall (covering)
  faq_status (stage, category_code)            the kind counts of a stage (covering, already grouped)
  faq_status (rid)                             from a search hit to its row
  reviews (faq_version_id, id)                 the last decision on a version
  holds (faq_id) where not lifted              whether a FAQ is held
  release_items (faq_version_id)               whether a version was ever released
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE faq_status(
        faq_id TEXT PRIMARY KEY, rid INTEGER NOT NULL, category_code TEXT NOT NULL, category TEXT NOT NULL,
        priority INTEGER NOT NULL, question TEXT NOT NULL, version INTEGER NOT NULL,
        stage TEXT NOT NULL, serving INTEGER NOT NULL) WITHOUT ROWID""")
    op.execute("CREATE INDEX faq_status_cat_id ON faq_status(category_code, faq_id)")
    op.execute("CREATE INDEX faq_status_cat_stage ON faq_status(category_code, stage, faq_id)")
    op.execute("CREATE INDEX faq_status_stage ON faq_status(stage, faq_id)")
    op.execute("CREATE INDEX faq_status_stage_cat ON faq_status(stage, category_code)")
    op.execute("CREATE INDEX faq_status_rid ON faq_status(rid)")
    try:
        op.execute("CREATE VIRTUAL TABLE faq_search USING fts5(text, tokenize='trigram')")
    except Exception:  # an SQLite built without FTS5 or the trigram tokenizer: same queries, no index
        op.execute("CREATE TABLE faq_search(id INTEGER PRIMARY KEY, text TEXT NOT NULL)")
    op.execute("CREATE INDEX reviews_version ON reviews(faq_version_id, id)")
    op.execute("CREATE INDEX holds_open ON holds(faq_id) WHERE lifted_at=''")
    op.execute("CREATE INDEX release_items_version ON release_items(faq_version_id)")
