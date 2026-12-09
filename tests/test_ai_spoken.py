"""AI-drafted spoken versions: the checks on what the drafter returns. All content is made up."""

import json

import ai_spoken as spoken

from datetime import date

from p6ri.domain.faq import FaqVersion, SearchEntry
from test_knowledge_db import base  # noqa: F401

ANSWER = "ผู้มีสิทธิรับเงินช่วยเหลือเดือนละ 1,000 บาท เมื่อมีอายุครบ 60 ปี และต้องไม่เคยรับสิทธิเดียวกันจากหน่วยงานอื่น"
GOOD = "ผู้มีสิทธิรับเงินช่วยเหลือเดือนละ 1,000 บาท เมื่ออายุครบ 60 ปีค่ะ และต้องไม่เคยรับสิทธิเดียวกันจากหน่วยงานอื่น รายละเอียดทั้งหมดอ่านได้ในฉบับเต็มค่ะ"


def test_a_spoken_draft_must_keep_the_numbers_the_length_and_the_pointer_to_the_full_text():
    assert spoken.problems_of(GOOD, ANSWER) == []
    assert any("ตัวเลข" in p for p in spoken.problems_of(GOOD.replace("1,000", "2,000"), ANSWER))
    assert any("ฉบับเต็ม" in p for p in spoken.problems_of(GOOD.replace("รายละเอียดทั้งหมดอ่านได้ในฉบับเต็มค่ะ", "จบแล้วค่ะ"), ANSWER))
    assert any("ยาวเกิน" in p for p in spoken.problems_of(GOOD + "ก" * 400, ANSWER))
    assert any("ลิงก์" in p for p in spoken.problems_of(GOOD.replace("อ่านได้", "ดูที่ https://example.test อ่านได้"), ANSWER))
    assert any("ไม่มาจาก" in p for p in spoken.problems_of("สภาพอากาศวันนี้แจ่มใสมากและท้องฟ้าโปร่งตลอดทั้งวันเลยค่ะ ลองไปเดินเล่นกัน ดูฉบับเต็มค่ะ", ANSWER))
    assert spoken.problems_of("", ANSWER)


def test_import_adds_a_draft_in_the_ai_name_keeps_the_answer_and_never_overwrites_a_spoken_version(base, tmp_path):  # noqa: F811
    base.register(SearchEntry("C99-001", "เงินช่วยเหลือผู้สูงอายุคืออะไร", ()), "หมวดทดสอบ", 1)
    base.add_version(FaqVersion("C99-001", 0, ANSWER, (), "draft", date.min, None), "เงินช่วยเหลือผู้สูงอายุคืออะไร", "เจ้าหน้าที่ทดสอบ")
    (tmp_path / "result-1.json").write_text(json.dumps([{"faq_id": "C99-001", "found": True, "spoken": GOOD},
                                                         {"faq_id": "C99-404", "found": True, "spoken": GOOD}], ensure_ascii=False), encoding="utf-8")
    spoken.check(tmp_path, apply=True, base=base)
    after = base.current("C99-001", preview=True)
    assert after.spoken == GOOD and after.answer == ANSWER and after.version == 2
    spoken.check(tmp_path, apply=True, base=base)  # a second run must not change a version that already has a spoken text
    assert base.current("C99-001", preview=True).version == 2
