"""Replace misleading answers with corrected AI drafts, each only if its evidence passes the AI-draft checks.

  apply_corrections.py FILE            check, change nothing
  apply_corrections.py FILE --apply    back up the knowledge database, then save the new versions

A correction is an AI draft like any other: users see it with the "not yet checked" label, and the
reason for the change is left on it for the reviewer. Nothing is approved or published.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ai_answers import problems_of  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import Evidence, FaqVersion  # noqa: E402
from p6ri.domain.publication import AI_DRAFT_AUTHOR  # noqa: E402
from review_packet import document_texts  # noqa: E402

SOURCE = "Claude Sonnet 5.5"


def passages(data: dict, item: dict) -> list[dict]:
    return [dict(zip(("document_id", "locator", "quote"), data["quotes"][key])) for key in item["quotes"]]


def check(data: dict, texts: dict[str, str]) -> dict[str, list[str]]:
    """faq_id -> why it is refused (empty list: it passes)."""
    return {item["faq_id"]: problems_of({"answer": item["answer"], "passages": passages(data, item)}, texts)
            for item in data["corrections"]}


def apply(base: KnowledgeBase, data: dict, titles: dict[str, str]) -> list[str]:
    done = []
    for item in data["corrections"]:
        found = base.detail(item["faq_id"])
        old = found["faq"]
        if old.answer == item["answer"]:
            continue  # already applied
        evidence = tuple(Evidence(titles[p["document_id"]], p["locator"], p["quote"], False)
                         for p in passages(data, item))
        version = base.add_version(
            FaqVersion(item["faq_id"], 0, item["answer"], evidence, "draft", date.min, None, old.conditions),
            found["question"], AI_DRAFT_AUTHOR)
        base.add_findings(item["faq_id"], version, [{
            "severity": "medium", "type": "correction",
            "problem": f"คำตอบนี้ {SOURCE} แก้ใหม่ กรุณาเทียบกับตัวบท เหตุที่แก้: {item['why']}"}], source=SOURCE)
        done.append(item["faq_id"])
    return done


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    data = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    refused = {k: v for k, v in check(data, document_texts(ROOT / "data/documents")).items() if v}
    for faq_id, why in refused.items():
        print(faq_id, "ไม่ผ่าน:", " / ".join(why))
    if refused:
        return 1
    print(f"ผ่านการตรวจหลักฐานทั้ง {len(data['corrections'])} ข้อ")
    if "--apply" not in argv[1:]:
        print("ยังไม่ได้เปลี่ยนอะไร ใส่ --apply เพื่อบันทึกจริง")
        return 0
    print("สำรองไว้ที่", base.backup("before-corrections"))
    print("แก้แล้ว:", ", ".join(apply(base, data, dict(base.documents()))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
