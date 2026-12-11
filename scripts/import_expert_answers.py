"""Take in the answers an outside AI wrote in the expert workbook, as drafts that users never see.

  import_expert_answers.py FILE            say what would be taken in and what is left out, change nothing
  import_expert_answers.py FILE --apply    back up the knowledge database, then take them in

FILE is the "4 ยังไม่มีคำตอบ" tab saved as JSON ({"values": [[header...], [row...]]}).

The filter only looks at the shape of the evidence (long enough, an official address, not reused for
many questions). It does not show that an answer is right or that the quote is really there: every
draft stays hidden until a person has checked it, corrected it and saved it in the review screen.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import Condition, Evidence, FaqVersion  # noqa: E402
from p6ri.domain.publication import EXTERNAL_AI_AUTHOR  # noqa: E402

CODE, QUESTION, STATUS, AUDIENCE = "รหัส", "คำถาม", "สถานะ", "ใช้กับ"
ANSWER, EXCEPTIONS = "คำตอบสั้น 2-4 บรรทัด", "เงื่อนไขและข้อยกเว้น"
QUOTE, DOCUMENT, LINK = "ข้อความจากเอกสาร คัดตรงตัว", "ชื่อเอกสาร มาตรา/ข้อ", "ลิงก์ฉบับทางการ"
ANSWERED = "ตอบได้ มีหลักฐาน"
MIN_QUOTE = 30  # characters without spaces: less than this cannot support an answer
MAX_REUSE = 2  # the same quote under more questions than this is not evidence for each
OFFICIAL = (".go.th", ".or.th")
LOCATOR = "ตามที่ AI ภายนอกระบุ ยังไม่ได้ตรวจ"
MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")


def rows_of(values: list[list[str]]) -> list[dict]:
    head = values[0]
    return [{name: (row[i] if i < len(row) else "").strip() for i, name in enumerate(head)} for row in values[1:]]


def links(row: dict) -> list[str]:
    return [word for word in row[LINK].split() if word.startswith("http")]


def left_out(row: dict, reuse: Counter) -> str:
    """Why a row is not taken in; empty when it may be."""
    if row[STATUS] != ANSWERED or not row[ANSWER]:
        return "ไม่มีคำตอบ"
    if len(re.sub(r"\s+", "", row[QUOTE])) < MIN_QUOTE:
        return "ข้อความอ้างอิงสั้นเกินไป"
    found = links(row)
    if not found or not all(urlsplit(u).netloc.endswith(OFFICIAL) for u in found):
        return "ลิงก์ไม่ใช่เว็บทางการ"
    if reuse[row[QUOTE]] > MAX_REUSE:
        return "ข้อความอ้างอิงเดียวใช้หลายคำถาม"
    if not row[DOCUMENT]:
        return "ไม่บอกชื่อเอกสาร"
    return ""


def draft_of(row: dict) -> FaqVersion:
    answer = row[ANSWER] + (f"\n\nเงื่อนไขและข้อยกเว้น: {row[EXCEPTIONS]}" if row[EXCEPTIONS] else "")
    evidence = Evidence(row[DOCUMENT], LOCATOR, row[QUOTE], False, links(row)[0])
    conditions = (MEMBER,) if row[AUDIENCE] == "สมาชิก กบข." else ()
    return FaqVersion(row[CODE], 0, answer, (evidence,), "draft", date.min, None, conditions)


def take_in(base: KnowledgeBase, rows: list[dict], apply: bool) -> Counter:
    """Counts by outcome. A question that already has any answer is never touched."""
    reuse = Counter(r[QUOTE] for r in rows if r[QUOTE])
    counts: Counter = Counter()
    for row in rows:
        reason = left_out(row, reuse)
        if not reason:
            found = base.detail(row[CODE])
            if not found:
                reason = "ไม่มีข้อนี้ในคลัง"
            elif base.has_versions(row[CODE]):
                reason = "ข้อนี้มีคำตอบอยู่แล้ว"
        if reason:
            counts[reason] += 1
            continue
        if apply:
            base.add_version(draft_of(row), found["question"], EXTERNAL_AI_AUTHOR)
        counts["นำเข้า"] += 1
    return counts


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    data = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    apply = "--apply" in argv[1:]
    if apply:
        print("สำรองไว้ที่", base.backup("before-external-ai"))
    counts = take_in(base, rows_of(data["values"]), apply)
    for name, number in counts.most_common():
        print(f"{number:5}  {name}")
    print("นำเข้าแล้ว (ซ่อนจากผู้ใช้)" if apply else "ยังไม่ได้เปลี่ยนอะไร ใส่ --apply เพื่อนำเข้าจริง")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
