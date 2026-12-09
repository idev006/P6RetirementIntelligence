"""Export, edit in a spreadsheet, take back. All content is made up."""

import csv
import io

import expert_sheet as sheet
from test_knowledge_db import base  # noqa: F401

ANSWER = "- ยืมได้ครั้งละ 7 วัน\n- ต้องคืนที่เดิม และแจ้งผู้ดูแลทุกครั้งก่อนยืมของชิ้นถัดไป"


def edited(base, **values):  # noqa: F811
    rows = sheet.export_rows(base, everything=True)
    first = next(r for r in rows if r["รหัส"] == "A")
    first.update({"คำตอบ (ผู้เชี่ยวชาญ)": sheet.protect(ANSWER), "ชื่อเอกสารอ้างอิง": "เอกสารสมมติ",
                  "หน้า/มาตรา": "ข้อ 1", "ข้อความอ้างอิงตรงตัว": "ยืมได้ครั้งละ 7 วัน", "ผู้เขียน": "ก",
                  "ผู้ตรวจ": "ข", "สถานะ": "อนุมัติ", **values})
    return sheet.to_csv(rows)


def test_what_a_person_did_not_touch_is_not_read(base):  # noqa: F811
    counts, report = sheet.take_back(base, sheet.to_csv(sheet.export_rows(base, everything=True)))
    assert counts["approved"] == counts["draft"] == 0 and not report


def test_an_approved_row_comes_back_exactly_and_says_what_still_blocks_publishing(base):  # noqa: F811
    base.set_category("A", "room", "procedure", "self")
    counts, report = sheet.take_back(base, edited(base, **{"ประโยคที่ตอบ": "ยืมได้ครั้งละ 7 วัน",
                                                           "ใช้กับใคร": "ไม่เป็นสมาชิก กบข.",
                                                           "วันมีผล": "1/10/2569"}))
    assert counts["approved"] == 1
    faq = base.current("A", preview=True)
    assert faq.answer == ANSWER and faq.key == "ยืมได้ครั้งละ 7 วัน"
    assert faq.conditions[0].allowed == ("no",) and faq.effective_from.isoformat() == "2026-10-01"
    assert base.tags("A") == ("room", "procedure", "self")
    assert any("ยังเผยแพร่ไม่ได้" in line for line in report)


def test_mistakes_are_named_in_thai_and_nothing_of_that_item_is_written(base):  # noqa: F811
    versions = base.counts()["faq_versions"]
    for change, words in (({"ผู้ตรวจ": "ก"}, "คนละคน"), ({"ประโยคที่ตอบ": "ไม่มีในคำตอบ"}, "ตรงตัว"),
                          ({"หน้า/มาตรา": ""}, "หลักฐานครบ"), ({"สถานะ": "โอเค"}, "ไม่รู้จัก"),
                          ({"วันมีผล": "พรุ่งนี้"}, "วันมีผล")):
        counts, report = sheet.take_back(base, edited(base, **change))
        assert counts["approved"] == 0 and words in report[0], change
    assert base.counts()["faq_versions"] == versions


def test_cells_a_spreadsheet_would_treat_as_formulas_are_protected(base):  # noqa: F811
    assert sheet.protect("- ข้อ") == " - ข้อ" and sheet.unprotect(" - ข้อ\r\nต่อ") == "- ข้อ\nต่อ"
    rows = list(csv.DictReader(io.StringIO(edited(base))))
    assert next(r for r in rows if r["รหัส"] == "A")["คำตอบ (ผู้เชี่ยวชาญ)"].startswith(" - ")


def test_a_listed_pack_keeps_its_order_notes_and_still_imports(base):  # noqa: F811
    wanted = sheet.wanted_list("# หัวข้อ\nZZZ |\nA | ระวังเรื่องนี้\n")
    rows, unknown = sheet.review_rows(base, wanted)
    assert unknown == ["ZZZ"] and rows[0]["รหัส"] == "A" and "ระวังเรื่องนี้" in rows[0]["ข้อควรตรวจ"]
    rows[0].update({"คำตอบ (ผู้เชี่ยวชาญ)": ANSWER, "ผู้เขียน": "ก", "สถานะ": "ร่างแล้ว"})
    text = sheet.to_csv(rows, sheet.REVIEW_ORDER)
    assert text.splitlines()[0].startswith("รหัส,คำถาม,ข้อควรตรวจ")
    assert sheet.take_back(base, text)[0]["draft"] == 1 and base.current("A", preview=True).answer == ANSWER
