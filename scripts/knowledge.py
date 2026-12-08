"""Load and inspect the knowledge database (data/knowledge/knowledge.db, ignored by Git).

  knowledge.py seed             questions, phrasings, documents and unreviewed POC text
  knowledge.py import FILE.csv  expert spreadsheet; publishes only fully reviewed rows
  knowledge.py status
"""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import build_question_list as questions_list  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, PublicationRefused  # noqa: E402
from p6ri.adapters.poc_file import PocFileRepository  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import Condition, Evidence, FaqVersion, SearchEntry  # noqa: E402
from p6ri.domain.publication import Authorship  # noqa: E402

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
APPROVED, DRAFTS, REMOVED = "อนุมัติ", ("ร่างแล้ว", "ตรวจแล้ว"), "ตัดออก"


def seed(base: KnowledgeBase, root: Path = ROOT) -> None:
    index = root / "data" / "documents" / "index.json"
    if index.is_file():
        for document_id, info in json.loads(index.read_text(encoding="utf-8")).items():
            base.add_document(document_id, info["title"], info["sha256"],
                              f"data/documents/{document_id}.pdf", info["retrieved"])
    questions, problems = questions_list.load()
    if problems:
        raise SystemExit("\n".join(problems))
    variants = questions_list.phrasings()
    for q in questions:
        base.register(q.id, q.category, q.priority,
                      SearchEntry(q.id, q.text, tuple(variants.get(q.id, []))))
        if not base.has_versions(q.id):  # never overwrite work done on a question
            base.add_version(FaqVersion(q.id, 1, "", (), "question", date.min, None), q.text)
    poc = root / "data" / "poc" / "faq.json"
    if poc.is_file():
        source = PocFileRepository(poc)
        base.set_topics(source.topics())
        for entry in source.entries():
            base.register(entry.faq_id, "ทดลอง: พ.ร.บ.กบข. (ยังไม่รับรอง)", 3, entry)
            base.add_version(source.get_current(entry.faq_id), entry.question)


def import_csv(base: KnowledgeBase, text: str) -> tuple[dict[str, int], list[str]]:
    """Rows sharing a code add evidence to one answer. Nothing is published by default."""
    grouped: dict[str, list[dict]] = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
        grouped.setdefault(row["รหัส"].strip(), []).append(row)
    counts, refused = {"published": 0, "draft": 0, "withdrawn": 0, "skipped": 0}, []
    for code, rows in grouped.items():
        first = rows[0]
        state = first["สถานะ"].strip()
        if state not in (APPROVED, REMOVED, *DRAFTS):
            counts["skipped"] += 1
            continue
        status = {APPROVED: "published", REMOVED: "withdrawn"}.get(state, "draft")
        verified = status == "published"  # the reviewer's approval covers the quotes
        evidence = tuple(
            Evidence(r["ชื่อเอกสารอ้างอิง"].strip(), r["หน้า/มาตรา"].strip(),
                     r["ข้อความอ้างอิงตรงตัว"], verified)
            for r in rows if r["ข้อความอ้างอิงตรงตัว"].strip())
        try:
            since = date.fromisoformat(first["วันมีผล"].strip()) if first["วันมีผล"].strip() else date.min
            applies = (MEMBER,) if "สมาชิก กบข" in first["ใช้กับใคร"] and \
                "ไม่เป็น" not in first["ใช้กับใคร"] else ()
            base.register(code, first["หมวด"], int(first["ความสำคัญ"]),
                          SearchEntry(code, first["คำถาม"], tuple(
                              v.strip() for v in first["คำพูดแบบอื่น (ร่าง)"].split("/") if v.strip())))
            base.add_version(
                FaqVersion(code, 1, first["คำตอบ (ผู้เชี่ยวชาญ)"], evidence, status, since, None,
                           applies),
                first["คำถาม"].strip(),
                Authorship(first["ผู้เขียน"].strip(), first["ผู้ตรวจ"].strip()))
            counts[status] += 1
        except (PublicationRefused, ValueError) as error:
            refused.append(str(error) if code in str(error) else f"{code}: {error}")
    return counts, refused


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    if argv[:1] == ["seed"]:
        seed(base)
    elif argv[:1] == ["import"]:
        counts, refused = import_csv(base, Path(argv[1]).read_text(encoding="utf-8-sig"))
        print(counts)
        print("\n".join(refused))
    elif argv[:1] != ["status"]:
        print(__doc__)
        return 2
    print(base.counts())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
