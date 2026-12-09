"""AI-drafted answers (D-18): the checks that stand between the drafter and the knowledge base."""

import json

import ai_answers as ai
import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.composition import build_gateway
from p6ri.domain.faq import SearchEntry
from p6ri.domain.publication import AI_DRAFT_AUTHOR, stage
from test_knowledge_db import base  # noqa: F401

LAW = ("มาตรา ๕ ผู้ใดรับราชการมาแล้วไม่น้อยกว่า ๒๕ ปีบริบูรณ์ และออกจากราชการ ให้มีสิทธิได้รับบำนาญปกติ\n"
       "มาตรา ๖ ผู้รับบำนาญซึ่งต้องคดีจำคุก ให้ระงับการจ่ายบำนาญไว้จนกว่าคดีจะถึงที่สุด")
TEXTS = {"d1": LAW}
GOOD = {"faq_id": "Q-1", "found": True, "answer": "รับราชการครบ 25 ปี แล้วออกจากราชการ มีสิทธิรับบำนาญปกติ",
        "passages": [{"document_id": "d1", "locator": "มาตรา 5",
                      "quote": "ผู้ใดรับราชการมาแล้วไม่น้อยกว่า ๒๕ ปีบริบูรณ์ และออกจากราชการ ให้มีสิทธิได้รับบำนาญปกติ"}]}


def refused(**change):
    return ai.problems_of(GOOD | change, TEXTS)


def test_a_faithful_answer_passes():
    assert refused() == []


def test_a_quote_that_is_not_the_document_is_refused_but_spacing_and_digit_script_do_not_matter():
    bad = [{"document_id": "d1", "quote": "ผู้ใดรับราชการครบ ๓๐ ปี ให้มีสิทธิรับบำนาญ"}]
    assert any("ไม่ตรงกับเอกสาร" in p for p in refused(passages=bad))
    spaced = [{"document_id": "d1", "locator": "5",
               "quote": "ผู้ใดรับราชการมาแล้ว  ไม่น้อยกว่า 25 ปีบริบูรณ์ และออกจากราชการ\nให้มีสิทธิได้รับบำนาญปกติ"}]
    assert refused(passages=spaced) == []
    assert any("ไม่รู้จักเอกสาร" in p for p in refused(passages=[{"document_id": "zz", "quote": "x"}]))


def test_a_number_the_quotes_do_not_contain_is_refused():
    assert any("ตัวเลข" in p and "30" in p for p in refused(answer="รับราชการครบ 30 ปี มีสิทธิรับบำนาญปกติ"))
    assert refused(answer="รับราชการครบ ๒๕ ปี มีสิทธิรับบำนาญปกติ") == []  # Thai digits are the same number


def test_an_answer_that_says_things_the_evidence_does_not_is_refused():
    invented = "บำนาญจ่ายทุกวันสิ้นเดือนผ่านธนาคารกรุงไทยและต้องยื่นแบบทุกปีที่สำนักงานเขต"
    assert any("ไม่มาจากหลักฐาน" in p for p in refused(answer=invented))


def test_empty_long_unsourced_or_linked_answers_are_refused():
    assert refused(answer="") == ["ไม่มีคำตอบ"]
    assert refused(passages=[]) == ["ไม่มีหลักฐาน"]
    assert any("ยาวเกิน" in p for p in refused(answer="ก" * 1000))
    assert any("ลิงก์" in p for p in refused(answer=GOOD["answer"] + " ดู https://example.com"))


@pytest.fixture
def world(base, tmp_path):  # noqa: F811
    base.add_document("d1", "พ.ร.บ.สมมติ", "0" * 64, "none")
    base.register(SearchEntry("Q-1", "ต้องรับราชการกี่ปีจึงได้บำนาญ", ()), "หมวดทดสอบ", 1)
    base.register(SearchEntry("Q-2", "คำถามที่ AI ตอบไม่ได้", ()), "หมวดทดสอบ", 1)
    base.register(SearchEntry("Q-3", "คำถามที่ตอบแล้ว", ()), "หมวดทดสอบ", 1)
    folder = tmp_path / "drafts"
    folder.mkdir()
    return base, folder


def run(world, items, apply=True):
    base, folder = world
    (folder / "result-1.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    ai.check(folder, apply, base=base, texts=TEXTS)
    return base


def test_what_passes_becomes_an_ai_draft_that_needs_a_person_before_approval(world):
    base = run(world, [GOOD, {"faq_id": "Q-2", "found": False, "flag": "ไม่มีข้อมูล"},
                       GOOD | {"faq_id": "Q-3", "answer": "รับราชการครบ 99 ปี"}])
    faq = base.current("Q-1", preview=True)
    assert faq.answer == GOOD["answer"] and faq.evidence[0].document == "พ.ร.บ.สมมติ" and not faq.evidence[0].verified
    assert base.current("Q-2", preview=True) is None  # "not found" writes nothing
    assert base.current("Q-3", preview=True) is None  # a wrong number writes nothing
    item = next(r for r in base.listing() if r["faq_id"] == "Q-1")
    assert item["stage"] == "ai_draft" and stage(has_version=True, author=AI_DRAFT_AUTHOR) == "ai_draft"

    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base)
    shown = gateway.execute("studio.get", {"id": "Q-1"}, role="writer")["data"]["item"]
    assert shown["ai_draft"] and shown["machine"]
    blocked = gateway.execute("studio.approve", {"id": "Q-1", "version": "1", "by": "ข"}, role="head")
    assert blocked["kind"] == "error" and blocked["code"] == "evidence_not_opened"  # D-19: a person opens the evidence first
    gateway.execute("studio.open_evidence", {"id": "Q-1", "version": "1", "by": "ข"}, role="head")
    assert gateway.execute("studio.approve", {"id": "Q-1", "version": "1", "by": "ข"}, role="head")["code"] == "ok"
    fields = {"id": "Q-1", "version": "1", "question": "ต้องรับราชการกี่ปีจึงได้บำนาญ", "answer": GOOD["answer"],
              "by": "ก", "evidence": json.dumps([{"document": "พ.ร.บ.สมมติ", "locator": "มาตรา 5",
                                                   "quote": GOOD["passages"][0]["quote"]}])}
    assert gateway.execute("studio.save", fields, role="writer")["code"] == "ok"
    assert gateway.execute("studio.approve", {"id": "Q-1", "version": "2", "by": "ข"}, role="reviewer")["code"] == "ok"


def test_a_check_run_changes_nothing(world):
    base = run(world, [GOOD], apply=False)
    assert base.current("Q-1", preview=True) is None


def test_a_member_only_answer_is_marked_for_members(world):
    base = run(world, [GOOD | {"gpf_members_only": True}])
    assert base.current("Q-1", preview=True).conditions[0].field == "gpf_member"


def test_wrapped_lines_are_offered_together_with_their_context_and_cover_every_line():
    text = "\n".join(f"บรรทัดที่ {n} ของเอกสารสมมติที่ถูกตัดบรรทัดตามความกว้างหน้ากระดาษเท่านั้น" for n in range(40))
    chunks = ai.windows(text)
    assert all(len(c) <= ai.MAX_PARAGRAPH for _, _, c in chunks) and max(last - first for first, last, _ in chunks) >= 5
    assert {n for first, last, _ in chunks for n in range(first, last)} == set(range(40))
    assert ai.windows("สั้น") == []


def test_a_question_and_answer_page_is_cut_into_one_passage_per_question_never_between_a_question_and_its_answer():
    page = "\n\n".join(f"คำถาม: คำถามที่ {n} เรื่องสมมติ\nคำตอบ: คำตอบของข้อ {n} ยาวพอสมควรสำหรับทดสอบ\n(ที่มา เว็บสมมติ รหัส {n})" for n in range(1, 5))
    found = ai.windows(page)
    assert len(found) == 4
    assert all(c.startswith("คำถาม:") and "คำตอบ:" in c for _, _, c in found)  # the question travels with its answer
    long_one = "คำถาม: ข้อยาว\n" + "\n".join(f"บรรทัดที่ {n} ของคำตอบที่ยาวมากเกินหนึ่งท่อน" * 3 for n in range(60)) + "\n\nคำถาม: ข้อสั้น\nคำตอบ: สั้น\n\nคำถาม: ข้อสั้นสอง\nคำตอบ: สั้น"
    pieces = ai.windows(long_one)
    assert all(c.startswith("คำถาม: ข้อยาว") for _, _, c in pieces[:-2]) and pieces[-1][2].startswith("คำถาม: ข้อสั้นสอง")
