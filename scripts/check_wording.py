"""How well does lexical search find a question from another wording, at full catalogue size?

Searches the 324 question texts only (phrasings are held out of the index).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import build_question_list as build  # noqa: E402
from p6ri.application.engines.retrieval import RetrievalEngine  # noqa: E402
from p6ri.domain.faq import SearchEntry  # noqa: E402
from p6ri.domain.messages import Command  # noqa: E402


class Catalog:
    def __init__(self, entries: list[SearchEntry]) -> None:
        self._entries = entries

    def entries(self) -> list[SearchEntry]:
        return self._entries


def measure(depth: int = 8, indexed: int = 0, test_from: int | None = None) -> dict[str, float]:
    """indexed: how many phrasings per question join the index; the rest are the test."""
    questions, _ = build.load()
    all_variants = build.phrasings()
    entries = [SearchEntry(q.id, q.text, tuple(all_variants.get(q.id, [])[:indexed]))
               for q in questions]
    engine = RetrievalEngine(Catalog(entries), limit=depth)
    total = first = within5 = within = 0
    for code, variants in all_variants.items():
        for wording in variants[indexed if test_from is None else test_from:]:
            ids = [c.faq_id for c in
                   engine.handle(Command("retrieval.search", {"q": wording})).candidates]
            total += 1
            first += ids[:1] == [code]
            within5 += code in ids[:5]
            within += code in ids
    return {"wordings": total, "top1": round(100 * first / total, 1),
            "top5": round(100 * within5 / total, 1), f"top{depth}": round(100 * within / total, 1)}


if __name__ == "__main__":
    print("questions only      ", measure())
    print("same test, no extra ", measure(test_from=1))
    print("same test, +1 indexed", measure(indexed=1))
