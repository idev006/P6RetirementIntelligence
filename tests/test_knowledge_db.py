"""Knowledge database rules (blueprint §7). All content here is made up."""

import csv
import io
import sqlite3
from datetime import date

import pytest

import build_question_list
import knowledge
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository, PublicationRefused
from p6ri.adapters.memory import FixedClock, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import Evidence, SearchEntry, Topic
from p6ri.domain.publication import Authorship

CLOCK = FixedClock(date(2026, 12, 8))
PEOPLE = Authorship("ผู้เขียนสมมติ", "ผู้ตรวจสมมติ")


@pytest.fixture
def base(tmp_path):
    base = KnowledgeBase(tmp_path / "k.db")
    base.register("A", "หมวด", 1, SearchEntry("A", "จองห้องประชุมตัวอย่าง", ("จองห้อง",)))
    return base


def ask(base, preview=False, q="จองห้องประชุมตัวอย่าง"):
    gateway = build_gateway(KnowledgeRepository(base, preview), CLOCK, preview=preview)
    return gateway.chat("u", q)


def test_published_version_is_delivered_exactly(base):
    faq = synthetic_faq("A")
    base.add_version(faq, "จองห้องประชุมตัวอย่าง", PEOPLE)
    result = ask(base)
    assert result["answers"][0]["text"] == faq.answer
    assert len(result["answers"][0]["references"]) == 2


@pytest.mark.parametrize(("changes", "who", "reason"), [
    ({"answer": " "}, PEOPLE, "no answer"),
    ({"evidence": ()}, PEOPLE, "no evidence"),
    ({"evidence": (Evidence("d", "p1", "q", False),)}, PEOPLE, "not verified"),
    ({"evidence": (Evidence("d", "", "q", True),)}, PEOPLE, "locator"),
    ({}, Authorship("คนเดียว", "คนเดียว"), "different person"),
    ({}, Authorship("คนเดียว", ""), "required"),
])
def test_incomplete_content_cannot_be_published(base, changes, who, reason):
    with pytest.raises(PublicationRefused, match=reason):
        base.add_version(synthetic_faq("A", **changes), "q", who)
    assert base.current("A") is None


def test_draft_does_not_hide_published_and_withdrawal_does(base):
    base.add_version(synthetic_faq("A"), "จองห้องประชุมตัวอย่าง", PEOPLE)
    base.add_version(synthetic_faq("A", answer="ร่างใหม่", status="draft"), "จองห้องประชุมตัวอย่าง")
    assert base.current("A").version == 1
    base.add_version(synthetic_faq("A", status="withdrawn"), "จองห้องประชุมตัวอย่าง", PEOPLE)
    assert (base.current("A").status, ask(base)["answers"]) == ("withdrawn", [])


def test_identical_content_does_not_create_a_version(base):
    first = base.add_version(synthetic_faq("A"), "q", PEOPLE)
    assert base.add_version(synthetic_faq("A"), "q", PEOPLE) == first == 1


@pytest.mark.parametrize("statement", [
    "UPDATE faq_versions SET answer_exact='x'", "DELETE FROM faq_versions",
    "UPDATE document_evidence SET quote_exact='x'", "DELETE FROM faq_references",
])
def test_history_cannot_be_edited_even_with_sql(base, tmp_path, statement):
    base.add_version(synthetic_faq("A"), "q", PEOPLE)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        sqlite3.connect(tmp_path / "k.db").execute(statement)


def test_question_without_answer_is_not_offered_to_users(base):
    base.add_version(synthetic_faq("A", answer="", evidence=(), status="question"), "q")
    assert KnowledgeRepository(base).entries() == [] == KnowledgeRepository(base, True).entries()


def test_unreviewed_content_needs_preview(base):
    base.add_version(synthetic_faq("A", status="poc_draft"), "จองห้องประชุมตัวอย่าง")
    assert ask(base)["answers"] == []
    assert ask(base, preview=True)["answers"][0]["unverified"] is True


def sheet(**values):
    row = dict.fromkeys(build_question_list.HEADER, "")
    row.update({"รหัส": "C99-001", "หมวด": "หมวดสมมติ", "ความสำคัญ": "1",
                "คำถาม": "คำถามสมมติ", "คำตอบ (ผู้เชี่ยวชาญ)": "คำตอบสมมติ",
                "ชื่อเอกสารอ้างอิง": "เอกสารสมมติ", "หน้า/มาตรา": "หน้า 1",
                "ข้อความอ้างอิงตรงตัว": "ข้อความสมมติ", "ผู้เขียน": "ก", "ผู้ตรวจ": "ข",
                "สถานะ": "อนุมัติ", **values})
    return row


def as_csv(*rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, build_question_list.HEADER)
    writer.writeheader()
    writer.writerows(rows)
    return "﻿" + buffer.getvalue()


def test_expert_spreadsheet_publishes_only_reviewed_rows(base):
    counts, refused = knowledge.import_csv(base, as_csv(
        sheet(), sheet(**{"หน้า/มาตรา": "หน้า 2", "ข้อความอ้างอิงตรงตัว": "ข้อความที่สอง"}),
        sheet(**{"รหัส": "C99-002", "สถานะ": "ร่างแล้ว"}),
        sheet(**{"รหัส": "C99-003", "สถานะ": "รอผู้เชี่ยวชาญ"}),
        sheet(**{"รหัส": "C99-004", "ผู้ตรวจ": "ก"})))
    assert counts == {"published": 1, "draft": 1, "withdrawn": 0, "skipped": 1}
    assert len(refused) == 1 and "C99-004" in refused[0]
    assert len(base.current("C99-001").evidence) == 2
    assert base.current("C99-002") is None and base.current("C99-004") is None


def test_topics_and_documents_are_stored(base):
    base.set_topics([Topic("t", "หัวข้อ", ("คำ",))])
    base.add_document("doc", "ชื่อ", "ab" * 32, "data/documents/doc.pdf")
    base.add_document("doc", "ชื่อ", "ab" * 32, "data/documents/doc.pdf")
    assert base.topics() == [Topic("t", "หัวข้อ", ("คำ",))]
    assert base.counts()["documents"] == 1
