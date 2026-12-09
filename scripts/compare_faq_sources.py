"""Which questions of an outside FAQ have no close question in our catalog? (Questions only: no answer is read or copied.)

  compare_faq_sources.py FAQ.csv [FAQ.csv ...] [--out FILE]

Each input is a faq-*.csv written by collect_documents.py (column "คำถาม"). Every question is compared with
every question and other way of asking in the knowledge base, by the same character-overlap measure the studio
uses to suggest the closest FAQ. The report lists, for each outside question, the closest FAQ of ours and a
verdict. It changes nothing; what to do with a gap (write a FAQ, add a way of asking) is for the staff to decide.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.insight import MATCH_AT, similarity  # noqa: E402

HEADER = ["แหล่ง", "รหัสในเว็บ", "คำถามของแหล่ง", "ข้อที่ใกล้ที่สุดของเรา", "คำถามของเรา", "สถานะข้อของเรา", "ความคล้าย", "ผล"]


def known(base: KnowledgeBase) -> list[tuple[str, str]]:
    """(FAQ code, a way of asking it) for every FAQ of ours, in any stage."""
    phrasings = base.phrasings()
    return [(r["faq_id"], text) for r in base.listing() for text in (r["question"], *phrasings.get(r["faq_id"], ()))]


def compare(questions: list[tuple[str, str, str]], base: KnowledgeBase) -> list[dict]:
    """questions are (source, id, text)."""
    ours, stages = known(base), {r["faq_id"]: (r["question"], r["stage"]) for r in base.listing()}
    rows = []
    for source, item, text in questions:
        score, code = max(((similarity(text, asked), faq_id) for faq_id, asked in ours), default=(0.0, ""))
        near = score >= MATCH_AT
        rows.append({"แหล่ง": source, "รหัสในเว็บ": item, "คำถามของแหล่ง": text,
                     "ข้อที่ใกล้ที่สุดของเรา": code if near else "", "คำถามของเรา": stages[code][0] if near else "",
                     "สถานะข้อของเรา": stages[code][1] if near else "", "ความคล้าย": round(score, 2),
                     "ผล": "มีข้อใกล้เคียง" if near else "ยังไม่มีข้อใกล้เคียง"})
    return rows


def read(paths: list[Path]) -> list[tuple[str, str, str]]:
    found = []
    for path in paths:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            found += [(path.stem, r["รหัสในเว็บ"], r["คำถาม"]) for r in csv.DictReader(handle) if r.get("คำถาม")]
    return found


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    files = [Path(a) for a in argv if not a.startswith("--") and (not argv or a != (argv[argv.index("--out") + 1] if "--out" in argv else ""))]
    if not files:
        print(__doc__)
        return 2
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else files[0].parent / "faq_gaps.csv"
    rows = compare(read(files), KnowledgeBase(ROOT / KNOWLEDGE_FILE))
    with open(out, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, HEADER)
        writer.writeheader()
        writer.writerows(rows)
    for source in dict.fromkeys(r["แหล่ง"] for r in rows):
        mine = [r for r in rows if r["แหล่ง"] == source]
        gaps = sum(r["ผล"] == "ยังไม่มีข้อใกล้เคียง" for r in mine)
        print(f"{source:14} {len(mine):4} คำถาม  มีข้อใกล้เคียง {len(mine) - gaps:3}  ยังไม่มี {gaps:3}")
    print(f"รายงานที่ {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
