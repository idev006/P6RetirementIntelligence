"""Verbatim excerpts and FAQ stages. All content is made up."""

import pytest

from evidence import excerpt
from p6ri.domain.publication import MACHINE_AUTHOR, STAGES, stage

DOCUMENT = "หัวเรื่อง\nข้อ ๑ ผู้ยืมต้องคืนอุปกรณ์[2] ภายในเจ็ดวัน\nนับจากวันยืม เว้นแต่ได้รับอนุญาต\nข้อ ๒ อื่น"


def test_excerpt_is_the_documents_own_words_whatever_the_spacing():
    text = excerpt(DOCUMENT, "ข้อ๑ผู้ยืมต้องคืนอุปกรณ์ภายใน", "เว้นแต่ได้รับอนุญาต")
    assert text == "ข้อ ๑ ผู้ยืมต้องคืนอุปกรณ์ ภายในเจ็ดวัน\nนับจากวันยืม เว้นแต่ได้รับอนุญาต"


@pytest.mark.parametrize(("start", "end", "reason"), [
    ("ข้อความที่ไม่มีอยู่ในเอกสาร", "เว้นแต่ได้รับอนุญาต", "0 times"),
    ("ข้อ ๑ ผู้ยืมต้องคืนอุปกรณ์", "ข้อความอื่นที่ไม่มี", "end not found"),
    ("ข้อ", "อนุญาต", "too short"),
])
def test_uncertain_place_is_rejected(start, end, reason):
    with pytest.raises(ValueError, match=reason):
        excerpt(DOCUMENT, start, end)


def test_anchor_matches_even_where_the_file_uses_legacy_glyphs():
    document = "ข้อ ๕ ให\uf70bจ\uf70aายเงินช\uf70aวยเหลือสมมติภายในกำหนด"
    text = excerpt(document, "ข้อ ๕ ใหจายเงินชวย", "ภายในกำหนด")  # as a viewer shows it
    assert text == "ข้อ ๕ ให้จ่ายเงินช่วยเหลือสมมติภายในกำหนด"


def test_text_with_unknown_glyphs_or_lost_tones_is_not_used():
    for damaged in ("ข้อ ๙ สมาชิกสมมติ\uf00bต้องแจ้งเจ้าหน้าที่ทุกครั้ง", "ข้อ ๙ สมาชิกสมมติตองแจ้งเจ้าหน้าที่ทุกครั้ง"):
        with pytest.raises(ValueError, match="damaged"):
            excerpt(damaged, "ข้อ ๙ สมาชิกสมมติ", "เจ้าหน้าที่ทุกครั้ง")


def test_text_that_lost_its_vowels_is_not_used():
    damaged = "ข้อ ๙ ผู้มีสิทธิยื่นคาขอรับบาเหน็จได้ที่หน่วยงานสมมติ"
    with pytest.raises(ValueError, match="damaged"):
        excerpt(damaged, "ข้อ ๙ ผู้มีสิทธิยื่น", "หน่วยงานสมมติ")


@pytest.mark.parametrize(("facts", "expected"), [
    ({"has_version": False}, "question"),
    ({"has_version": False, "backlog_status": "no_source"}, "no_source"),
    ({"has_version": False, "backlog_status": "damaged_source"}, "damaged_source"),
    ({"has_version": True, "author": MACHINE_AUTHOR}, "test_draft"),
    ({"has_version": True, "author": "ก"}, "expert_draft"),
    ({"has_version": True, "author": "ก", "decision": "return"}, "returned"),
    ({"has_version": True, "author": MACHINE_AUTHOR, "decision": "approve"}, "reviewed"),
    ({"has_version": True, "released": True}, "published"),
    ({"has_version": True, "released": True, "held": True}, "held"),
    ({"has_version": True, "released_before": True}, "withdrawn"),
])
def test_stage_follows_what_is_recorded(facts, expected):
    assert stage(**facts) == expected and expected in STAGES
