"""Apply the titles of phase2_titles.py (approved by the Owner, 2026-12-12). Safe to run again.

  apply_titles.py [KNOWLEDGE.db]

Each item gets a new version with the new title and the very same answer, evidence and conditions. The old title is
kept as a way of asking, so whoever types it still finds the item.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402


def apply(base: KnowledgeBase, titles: dict[str, str]) -> int:
    changed = 0
    for faq_id, title in titles.items():
        found = base.detail(faq_id)
        if not found or not found["faq"] or found["stage"] == "held" or found["question"] == title:
            continue
        old = found["question"]
        base.add_version(found["faq"], title, found["author"])
        base.add_drafted_phrasings([(faq_id, old)])
        changed += 1
    return changed


if __name__ == "__main__":
    from phase2_titles import MEMBERS, SHORTER

    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "knowledge" / "knowledge.db"
    base = KnowledgeBase(path)
    if len(sys.argv) <= 1:
        base.backup("before-titles")
    print("changed", apply(base, {**MEMBERS, **SHORTER}))
