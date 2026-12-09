"""Build the section index, the relations between sections and FAQ, and fill missing categories.

  relate.py                 rebuild everything a program can derive (edges made by people stay)
  relate.py impact DOC NUM  which FAQ cite a section, directly or through a reference
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from build_poc_faq import split_sections  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.dialogue import read  # noqa: E402
from p6ri.domain.relations import Item, document_kind, related, section_numbers  # noqa: E402
from review_packet import document_texts  # noqa: E402


def build(base: KnowledgeBase, texts: dict[str, str]) -> dict[str, int]:
    counts = {"sections": 0, "references": 0, "citations": 0, "categorised": 0, "related": 0}
    refers: dict[str, list[str]] = {}
    for document, title in base.documents():
        kind = document_kind(title)
        base.set_document_kind(document, kind)
        if kind not in ("act", "decree", "ministerial"):
            continue  # only legal texts are numbered by section
        sections = split_sections(texts.get(document, "").splitlines())
        base.replace_sections(document, sections)
        counts["sections"] += len(sections)
        for number, text in sections.items():
            targets = [f"{document}:{n}" for n in section_numbers(text) if n in sections and n != number]
            if targets:
                refers[f"{document}:{number}"] = targets
                counts["references"] += len(targets)
    base.replace_edges("section", "refers_to", "section",
                       [(source, target) for source, targets in refers.items() for target in targets])

    cited = {faq_id: tuple(f"{document}:{n}" for document, locator in places
                           for n in section_numbers(locator))
             for faq_id, places in base.citations().items()}
    base.replace_edges("faq", "cites", "section", [(f, s) for f, ss in cited.items() for s in ss])
    counts["citations"] = sum(map(len, cited.values()))

    # Categories help follow-up questions. Only gaps are filled: an item never competes with one
    # that already holds the same topic, aspect and subject.
    topics = base.topics()
    served = base.searchable(preview=True)
    taken = {(e.topic, e.aspect, e.subject) for e in served if e.topic and e.aspect}
    for entry in served:
        if entry.topic or entry.aspect:
            continue
        reading = read(entry.question, topics)
        key = (reading.topics[0] if reading.topics else "", reading.aspect, reading.subject)
        # Only a plain "topic + what is asked" question may steer follow-ups: a topic word inside
        # a longer sentence often names a person ("ผู้รับบำนาญ"), not the subject.
        if reading.plain and key not in taken:
            base.set_category(entry.faq_id, *key)
            taken.add(key)
            counts["categorised"] += 1

    items = [Item(e.faq_id, e.topic, e.aspect, e.subject, cited.get(e.faq_id, ()))
             for e in base.searchable(preview=True)]
    links = related(items, refers)
    base.replace_edges("faq", "related", "faq",
                       [(source, target) for source, targets in links.items() for target in targets])
    counts["related"] = sum(bool(t) for t in links.values())
    return counts


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    if argv[:1] == ["impact"] and len(argv) == 3:
        for faq_id, how in base.impact(argv[1], argv[2]):
            print(faq_id, how)
        return 0
    base.backup("before-relate")
    print(build(base, document_texts(ROOT / "data" / "documents")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
