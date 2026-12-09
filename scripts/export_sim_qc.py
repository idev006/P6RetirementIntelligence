"""Prepare what the QC team reads after a simulation run (ask_core.py): the catalog, and the answers to check. Writes under data/sim/.

  export_sim_qc.py RESULTS.jsonl [--strong 0.45]

  catalog.tsv        every FAQ: id, category, stage, question, other ways of asking (so a reader can tell whether a FAQ exists for a question)
  causes-N.json      the cases the bot did not answer, in slices, with what the search found: for judging WHY (retrieval gap, content gap, engine fault)
  answers.json       the answers to check against outside sources: those the bot gave, and those of the FAQs the search found with a strong score
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402

OUT = ROOT / "data" / "sim"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    results = [json.loads(line) for line in Path(argv[0]).read_text(encoding="utf-8").splitlines() if line.strip()]
    strong = float(argv[argv.index("--strong") + 1]) if "--strong" in argv[:-1] else 0.45
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    phrasings = base.phrasings()
    rows = base.listing()
    with open(OUT / "catalog.tsv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["faq_id", "category", "stage", "question", "other_ways_of_asking"])
        for r in rows:
            writer.writerow([r["faq_id"], r["category"], r["stage"], r["question"], " | ".join(phrasings.get(r["faq_id"], []))])

    unanswered, checks = [], []
    for case in results:
        for turn, reply in enumerate(case["replies"]):
            item = {"id": case["id"], "turn": turn, "person": case.get("persona", ""), "topic": case.get("topic", ""),
                    "likely_covered": case.get("likely_covered", ""), "conversation": [t for t in case["turns"][:turn + 1]],
                    "said": reply["said"], "bot_code": reply["code"], "bot_text": reply["text"],
                    "search_found": reply["candidates"]}
            if reply["answers"]:
                checks.append({**item, "why": "answered", "faq_id": reply["answers"][0]["faq_id"]})
            else:
                unanswered.append(item)
                if reply["candidates"] and reply["candidates"][0]["score"] >= strong:
                    checks.append({**item, "why": "strong_candidate", "faq_id": reply["candidates"][0]["faq_id"]})
    for check in checks:
        faq = base.current(check["faq_id"], preview=True)
        check["faq_question"] = next((r["question"] for r in rows if r["faq_id"] == check["faq_id"]), "")
        check["faq_answer"] = faq.answer if faq else ""
        check["faq_evidence"] = [{"document": e.document, "locator": e.locator, "quote": e.quote[:300]} for e in faq.evidence] if faq else []
    (OUT / "answers.json").write_text(json.dumps(checks, ensure_ascii=False, indent=1), encoding="utf-8")
    slices = 3
    size = -(-len(unanswered) // slices)
    for n in range(slices):
        part = unanswered[n * size:(n + 1) * size]
        (OUT / f"causes-{n + 1}.json").write_text(json.dumps(part, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"catalog {len(rows)} FAQ | unanswered {len(unanswered)} in {slices} slices | answers to check {len(checks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
