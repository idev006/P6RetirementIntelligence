"""Several passages per FAQ stay labelled; AI-drafted links come first. Content is made up."""

import pytest

from evidence import excerpt
from faq_from_documents import answer_of, likeness, proposals_of
from p6ri.domain.faq import SearchEntry
from test_knowledge_db import base  # noqa: F401


def test_each_passage_names_its_source():
    one = [("คู่มือสมมติ (สำเนา)", "หน้า 1", "ข้อความหนึ่ง")]
    assert answer_of(one) == "ข้อความหนึ่ง"
    two = one + [("กฎสมมติ", "ข้อ 2", "ข้อความสอง")]
    assert answer_of(two) == "[คู่มือสมมติ หน้า 1]\nข้อความหนึ่ง\n\n[กฎสมมติ ข้อ 2]\nข้อความสอง"


def test_same_question_in_other_words_is_recognised():
    assert likeness("ยืมอุปกรณ์ได้หรือไม่", "ยืมอุปกรณ์ได้ไหม") > 0.82
    assert likeness("ยืมอุปกรณ์ได้ไหม", "คืนอุปกรณ์ที่ไหน") < 0.82


def test_either_shape_of_a_proposal_file_is_read():
    keyed = {"a1": {"question": "ถาม", "evidence": [{"x": 1}], "related_faq": ["a2"]}}
    assert proposals_of(keyed)[0] | {"evidence": 0, "related_faq": 0} == {
        "key": "a1", "question": "ถาม", "passages": [{"x": 1}], "related": ["a2"],
        "evidence": 0, "related_faq": 0}


def test_text_whose_font_swapped_the_vowels_is_refused_and_split_am_is_joined():
    swapped = "ข้อ 2 ผู้รับบำนำญมีสิทธิขอรับบ ำเหน็จตำมอัตรำและวิธีกำรที่ก ำหนดไว้ในกฎนี้ทุกประกำร"
    with pytest.raises(ValueError, match="damaged"):
        excerpt(swapped, swapped[:20], swapped[-10:])
    split = "ผู้ยื่นต้องทํ\u0e32ตามขั้นตอนสมมติให้ครบถ้วน"
    assert "ทำ" in excerpt(split, split[:14], split[-10:])


def test_drafted_links_are_offered_before_derived_ones_and_survive_a_rebuild(base):  # noqa: F811
    for faq_id in ("B", "C"):
        base.register(SearchEntry(faq_id, f"คำถาม {faq_id}"), "หมวด", 1)
    base.replace_edges("faq", "related", "faq", [("A", "B")])
    base.add_edges("faq", "related", "faq", [("A", "C")], "ai_draft")
    assert base.related("A") == ["C", "B"]
    base.replace_edges("faq", "related", "faq", [])
    assert base.related("A") == ["C"]
