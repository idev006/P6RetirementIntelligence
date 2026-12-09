"""Comparing an outside FAQ's questions with ours. All content is made up."""

import csv

import compare_faq_sources as cmp

from p6ri.domain.faq import SearchEntry
from test_knowledge_db import base  # noqa: F401


def test_each_outside_question_gets_its_closest_of_ours_or_is_called_a_gap(base):  # noqa: F811
    base.register(SearchEntry("C99-001", "ยืมเก้าอี้สมมติได้กี่วัน", ("ขอยืมเก้าอี้นานแค่ไหน",)), "หมวดทดสอบ", 1)
    rows = cmp.compare([("แหล่งก", "1", "ขอยืมเก้าอี้ได้กี่วัน"), ("แหล่งก", "2", "ซื้อสลากกินแบ่งที่ไหน")], base)
    near, gap = rows
    assert near["ผล"] == "มีข้อใกล้เคียง" and near["ข้อที่ใกล้ที่สุดของเรา"] == "C99-001" and near["ความคล้าย"] >= 0.45
    assert gap["ผล"] == "ยังไม่มีข้อใกล้เคียง" and gap["ข้อที่ใกล้ที่สุดของเรา"] == ""
    assert list(near) == cmp.HEADER


def test_the_files_a_collection_wrote_are_read_by_their_question_column(tmp_path):
    path = tmp_path / "faq-x.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, ["ลำดับ", "รหัสในเว็บ", "คำถาม", "คำตอบ"])
        writer.writeheader()
        writer.writerow({"ลำดับ": 1, "รหัสในเว็บ": "55", "คำถาม": "คำถามหนึ่ง", "คำตอบ": "คำตอบที่ไม่ถูกอ่าน"})
        writer.writerow({"ลำดับ": 2, "รหัสในเว็บ": "56", "คำถาม": "", "คำตอบ": "ไม่มีคำถาม"})
    assert cmp.read([path]) == [("faq-x", "55", "คำถามหนึ่ง")]  # only the question is taken; the answer column is never touched
