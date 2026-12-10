"""Add AI-written ways of asking to FAQs, after a program throws away the ones that could mislead the search.

  add_phrasings.py PROPOSALS.jsonl                 show what would be kept and why the rest is dropped
  add_phrasings.py PROPOSALS.jsonl --apply         back up the knowledge database, then add what is kept
  add_phrasings.py PROPOSALS.jsonl --undo          remove again what the file added
  --db PATH                                        another knowledge database (a copy, for measuring)

PROPOSALS.jsonl: {"faq_id": "...", "phrasings": ["...", ...]}. They are questions only, never answers, and are kept
as AI drafts. A proposal is dropped when it holds personal data, is too short or long, already exists, is proposed
for two FAQs, or reads more like another FAQ's question than like its own.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.domain.dialogue import PERSONAL_DATA  # noqa: E402
from p6ri.domain.insight import similarity  # noqa: E402
from p6ri.domain.thai_text import normalize  # noqa: E402

SHORTEST, LONGEST = 8, 200
NEARLY_THE_SAME = 0.75  # this alike to another FAQ's wording: it would pull that one's users here
CLEARLY_CLOSER, WORTH_COMPARING = 0.10, 0.45


def sift(proposals: list[dict], known: dict[str, list[str]]) -> tuple[list[tuple[str, str]], Counter]:
    """(faq id, wording) to keep, and how many were dropped for each reason. known: faq id -> its wordings."""
    have = {normalize(t) for texts in known.values() for t in texts}
    wanted = [(p["faq_id"], " ".join(str(t).split())) for p in proposals for t in p["phrasings"]]
    owners: dict[str, set[str]] = {}
    for faq_id, text in wanted:
        owners.setdefault(normalize(text), set()).add(faq_id)
    kept, dropped, seen = [], Counter(), set()
    for faq_id, text in wanted:
        plain = normalize(text)
        if faq_id not in known:
            dropped["unknown faq"] += 1
        elif PERSONAL_DATA.search(text):
            dropped["personal data"] += 1
        elif not SHORTEST <= len(text) <= LONGEST:
            dropped["too short or long"] += 1
        elif plain in have or plain in seen:
            dropped["already there"] += 1
        elif len(owners[plain]) > 1:
            dropped["proposed for two"] += 1
        else:
            own = max(similarity(text, t) for t in known[faq_id])
            other = max((similarity(text, t) for i, texts in known.items() if i != faq_id for t in texts), default=0.0)
            if other >= NEARLY_THE_SAME and other > own or other >= WORTH_COMPARING and other >= own + CLEARLY_CLOSER:
                dropped["reads like another faq"] += 1
            else:
                kept.append((faq_id, text))
                seen.add(plain)
    return kept, dropped


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    from p6ri.adapters.knowledge_db import KnowledgeBase
    from p6ri.composition import KNOWLEDGE_FILE

    database = Path(argv[argv.index("--db") + 1]) if "--db" in argv else ROOT / KNOWLEDGE_FILE
    files = [a for a in argv if a.endswith(".jsonl")]
    if len(files) != 1:
        print(__doc__)
        return 2
    base = KnowledgeBase(database)
    proposals = [json.loads(x) for x in Path(files[0]).read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    if "--undo" in argv:
        pairs = [(p["faq_id"], " ".join(str(t).split())) for p in proposals for t in p["phrasings"]]
        print("removed", base.remove_drafted_phrasings(pairs))
        return 0
    phrasings = base.phrasings()
    known = {item["faq_id"]: [item["question"], *phrasings.get(item["faq_id"], [])] for item in base.listing()}
    kept, dropped = sift(proposals, known)
    print(f"keep {len(kept)}; dropped {sum(dropped.values())} {dict(dropped)}")
    if "--apply" in argv:
        print("backup:", base.backup("before-add-phrasings"))
        print("added", base.add_drafted_phrasings(kept))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
