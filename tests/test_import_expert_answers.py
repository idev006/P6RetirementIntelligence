"""Answers from an outside AI come in as drafts that users never see. All content here is made up."""

from collections import Counter
from datetime import date

import pytest

import import_expert_answers as importer
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository
from p6ri.adapters.memory import FixedClock
from p6ri.composition import build_gateway
from p6ri.domain.faq import SearchEntry
from p6ri.domain.publication import EXTERNAL_AI_AUTHOR
from p6ri.infrastructure.migrate import upgrade

QUESTION = "จองห้องประชุมตัวอย่าง"
HEAD = [importer.CODE, importer.QUESTION, importer.STATUS, importer.AUDIENCE, importer.ANSWER,
        importer.EXCEPTIONS, importer.QUOTE, importer.DOCUMENT, importer.LINK]
GOOD = ["A", QUESTION, importer.ANSWERED, "ทั้งสองกลุ่ม", "คำตอบสมมติ", "ข้อยกเว้นสมมติ",
        "ข้อความสมมติที่ยาวพอจะใช้เป็นหลักฐานได้จริงตามเกณฑ์", "เอกสารสมมติ", "https://example.go.th/a.pdf"]


def row(**changes):
    return importer.rows_of([HEAD, GOOD])[0] | {getattr(importer, k): v for k, v in changes.items()}


@pytest.fixture
def base(tmp_path):
    upgrade(tmp_path / "k.db")
    base = KnowledgeBase(tmp_path / "k.db")
    base.register(SearchEntry("A", QUESTION, ("จองห้อง",)), "หมวด", 1)
    return base


def ask(base):
    gateway = build_gateway(KnowledgeRepository(base, True), FixedClock(date(2026, 12, 11)), preview=True)
    return gateway.chat("u", QUESTION)["answers"]


def test_taken_in_but_hidden_even_in_test_mode(base):
    assert importer.take_in(base, [row()], apply=True)["นำเข้า"] == 1
    found = base.detail("A")
    assert (found["stage"], found["author"]) == ("external_draft", EXTERNAL_AI_AUTHOR)
    assert "ข้อยกเว้นสมมติ" in found["faq"].answer and not found["faq"].evidence[0].verified
    assert base.current("A", preview=True) is None and base.searchable(preview=True) == []
    assert ask(base) == []


def test_it_shows_once_a_person_has_saved_it(base):
    importer.take_in(base, [row()], apply=True)
    base.add_version(base.detail("A")["faq"], QUESTION, "เจ้าหน้าที่")
    assert base.detail("A")["stage"] == "expert_draft"
    assert [a["faq_id"] for a in ask(base)] == ["A"]


def test_a_dry_run_changes_nothing(base):
    assert importer.take_in(base, [row()], apply=False)["นำเข้า"] == 1
    assert not base.has_versions("A")


def test_an_existing_answer_is_never_touched(base):
    importer.take_in(base, [row()], apply=True)
    again = importer.take_in(base, [row(ANSWER="อีกคำตอบ")], apply=True)
    assert again["ข้อนี้มีคำตอบอยู่แล้ว"] == 1 and base.detail("A")["faq"].version == 1


@pytest.mark.parametrize(("changes", "reason"), [
    ({"STATUS": "หาเอกสารทางการไม่พบ"}, "ไม่มีคำตอบ"),
    ({"QUOTE": "แบบ 5300"}, "ข้อความอ้างอิงสั้นเกินไป"),
    ({"LINK": "https://blog.example.com/a"}, "ลิงก์ไม่ใช่เว็บทางการ"),
    ({"LINK": "https://example.go.th/a https://blog.example.com/b"}, "ลิงก์ไม่ใช่เว็บทางการ"),
    ({"DOCUMENT": ""}, "ไม่บอกชื่อเอกสาร"),
])
def test_weak_evidence_is_left_out(changes, reason):
    assert importer.left_out(row(**changes), Counter()) == reason


def test_a_quote_used_for_many_questions_is_left_out():
    assert importer.left_out(row(), Counter({GOOD[6]: 3})) == "ข้อความอ้างอิงเดียวใช้หลายคำถาม"
    assert importer.left_out(row(), Counter({GOOD[6]: 2})) == ""
