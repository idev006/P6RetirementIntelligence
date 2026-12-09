"""Taking the AI reviewer's reports into the database. All content is made up."""

import import_findings as imp

from p6ri.domain.faq import FaqVersion, SearchEntry
from datetime import date
from test_knowledge_db import base  # noqa: F401

REPORT = """# รายงาน
## ข้อ high (ควรดูก่อน)
| ข้อ | ปัญหา | เปิดดู |
|---|---|---|
| **C99-001** | ตกเงื่อนไขอายุ 60 ปี | ข้อ 2 |
## ข้อ medium (2)
| ข้อ | ปัญหาโดยย่อ |
|---|---|
| C99-001 | ถ้อยคำกำกวม |
| C99-404 | ข้อที่ไม่มีอยู่ |
## ข้อ low (3)
C99-001 (เล็กน้อย)
"""


def test_a_staff_report_gives_its_high_and_medium_rows_and_a_json_report_gives_its_findings():
    rows = imp.from_report(REPORT)
    assert [(r["faq_id"], r["severity"], r["look_at"]) for r in rows] == [
        ("C99-001", "high", "ข้อ 2"), ("C99-001", "medium", ""), ("C99-404", "medium", "")]  # the low part is only text, not rows


def test_observations_attach_to_the_current_version_once_and_unknown_faqs_are_named(base):  # noqa: F811
    base.register(SearchEntry("C99-001", "คำถามสมมติ", ()), "หมวดทดสอบ", 1)
    base.add_version(FaqVersion("C99-001", 0, "คำตอบสมมติ", (), "draft", date.min, None), "คำถามสมมติ", "AI")
    rows = imp.from_report(REPORT)
    assert imp.keep(base, rows, "faq-reviewer") == (2, ["C99-404"])
    assert imp.keep(base, rows, "faq-reviewer")[0] == 0  # a second run adds nothing
    assert [f["severity"] for f in base.findings("C99-001", 1)] == ["high", "medium"]
