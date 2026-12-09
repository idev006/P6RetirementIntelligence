"""Knowledge store rules (docs/design/KNOWLEDGE_STORE.md). All content here is made up."""

from p6ri.adapters.knowledge_db import SCHEMA_REVISION

import csv
import io
import sqlite3
from datetime import date

import pytest

import build_question_list
import knowledge
from p6ri.adapters.knowledge_db import (KnowledgeBase, KnowledgeRepository, PublicationRefused,
                                        current_revision)
from p6ri.adapters.memory import FixedClock, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import Condition, Evidence, SearchEntry, Topic
from p6ri.infrastructure.migrate import upgrade

CLOCK = FixedClock(date(2026, 12, 8))
QUESTION = "จองห้องประชุมตัวอย่าง"


def document(base, name="doc", status="current"):
    base.add_document(name, name, "ab" * 32, f"data/documents/{name}.pdf")
    base.set_document_status(name, status, "ผู้ดูแล")


def faq(answer="คำตอบสมมติ", name="doc", **extra):
    return synthetic_faq("A", answer=answer, evidence=(Evidence(name, "หน้า 1", "q", False),), **extra)


@pytest.fixture
def base(tmp_path):
    upgrade(tmp_path / "k.db")
    base = KnowledgeBase(tmp_path / "k.db")
    base.register(SearchEntry("A", QUESTION, ("จองห้อง",)), "หมวด", 1)
    document(base)
    return base


def approve(base, answer="คำตอบสมมติ", **extra):
    version = base.add_version(faq(answer, **extra), QUESTION, "ผู้เขียน")
    base.review("A", version, "ผู้ตรวจ", "approve")
    return version


def ask(base, preview=False):
    gateway = build_gateway(KnowledgeRepository(base, preview), CLOCK, preview=preview)
    return [a["text"] for a in gateway.chat("u", QUESTION)["answers"]]


def test_nothing_reaches_users_before_a_release(base):
    approve(base)
    assert base.pending_release() == [("A", 1)] and ask(base) == []
    base.release([("A", 1)], "หัวหน้าผู้เชี่ยวชาญ")
    assert ask(base) == ["คำตอบสมมติ"] and base.pending_release() == []


@pytest.mark.parametrize(("setup", "reason"), [
    (lambda b: b.add_version(faq(), QUESTION, "ก"), "not verified"),
    (lambda b: b.add_version(synthetic_faq("A", evidence=()), QUESTION, "ก"), "no evidence"),
    (lambda b: b.review("A", b.add_version(faq(name="ไม่มีในทะเบียน"), QUESTION, "ก"), "ข", "approve"),
     "marked current"),
    (lambda b: (document(b, "old", "superseded"),
                b.review("A", b.add_version(faq(name="old"), QUESTION, "ก"), "ข", "approve")),
     "marked current"),
])
def test_release_is_refused(base, setup, reason):
    setup(base)
    with pytest.raises(PublicationRefused, match=reason):
        base.release([("A", 1)], "หัวหน้า")
    assert base.counts()["releases"] == 0


def test_reviewer_differs_and_latest_decision_counts(base):
    version = base.add_version(faq(), QUESTION, "ผู้เขียน")
    with pytest.raises(PublicationRefused, match="different person"):
        base.review("A", version, "ผู้เขียน ", "approve")
    base.review("A", version, "ผู้ตรวจ", "approve")
    base.review("A", version, "ผู้ตรวจ", "return", "แก้คำ")
    with pytest.raises(PublicationRefused):
        base.release([("A", version)], "หัวหน้า")


def test_release_needs_a_name(base):
    approve(base)
    with pytest.raises(PublicationRefused, match="name"):
        base.release([("A", 1)], "  ")


def test_new_draft_does_not_change_what_users_see_and_rollback_restores(base):
    base.release([("A", approve(base))], "หัวหน้า")
    base.add_version(faq("ร่างใหม่"), QUESTION, "ผู้เขียน")
    assert ask(base) == ["คำตอบสมมติ"]
    base.release([("A", approve(base, "ฉบับสอง"))], "หัวหน้า")
    assert ask(base) == ["ฉบับสอง"]
    base.rollback_release("หัวหน้า")
    assert ask(base) == ["คำตอบสมมติ"] and base.counts()["releases"] == 3


def test_removal_and_hold(base):
    base.release([("A", approve(base))], "หัวหน้า")
    base.hold("A", "disputed", "ผู้ตรวจ")
    assert (base.current("A").status, ask(base)) == ("disputed", [])
    base.lift("A", "ผู้ตรวจ")
    assert ask(base) == ["คำตอบสมมติ"]
    base.release([], "หัวหน้า", remove=("A",))
    assert (base.current("A").status, ask(base), ask(base, preview=True)) == ("withdrawn", [], [])


def test_superseded_document_holds_what_cites_it(base):
    base.release([("A", approve(base))], "หัวหน้า")
    assert base.set_document_status("doc", "superseded", "ผู้ดูแล") == ["A"]
    assert (base.current("A").status, ask(base)) == ("suspended", [])


@pytest.mark.parametrize("statement", [
    "UPDATE faq_versions SET answer_exact='x'", "DELETE FROM faq_versions", "UPDATE evidence SET quote_exact='x'",
    "DELETE FROM reviews", "DELETE FROM releases", "UPDATE release_items SET release_id=9",
    "DELETE FROM audit_events",
])
def test_history_cannot_be_edited_even_with_sql(base, tmp_path, statement):
    base.release([("A", approve(base))], "หัวหน้า")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        sqlite3.connect(tmp_path / "k.db").execute(statement)


def test_question_in_backlog_is_not_offered(base):
    assert KnowledgeRepository(base, preview=True).entries() == [] and base.counts()["backlog"] == 1


def test_unreviewed_content_needs_preview(base):
    base.add_version(faq(), QUESTION)
    assert ask(base) == [] and ask(base, preview=True) == ["คำตอบสมมติ"]


def sheet(**values):
    row = dict.fromkeys(build_question_list.HEADER, "")
    row.update({"รหัส": "C99-001", "หมวด": "หมวดสมมติ", "ความสำคัญ": "1",
                "คำถาม": "คำถามสมมติ", "คำตอบ (ผู้เชี่ยวชาญ)": "คำตอบสมมติ",
                "ชื่อเอกสารอ้างอิง": "doc", "หน้า/มาตรา": "หน้า 1",
                "ข้อความอ้างอิงตรงตัว": "ข้อความสมมติ", "ผู้เขียน": "ก", "ผู้ตรวจ": "ข",
                "สถานะ": "อนุมัติ", **values})
    return row


def as_csv(*rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, build_question_list.HEADER)
    writer.writeheader()
    writer.writerows(rows)
    return "﻿" + buffer.getvalue()


def test_expert_spreadsheet_import_never_publishes(base):
    counts, refused = knowledge.import_csv(base, as_csv(
        sheet(), sheet(**{"หน้า/มาตรา": "หน้า 2", "ข้อความอ้างอิงตรงตัว": "ข้อความที่สอง"}),
        sheet(**{"รหัส": "C99-002", "สถานะ": "ร่างแล้ว"}),
        sheet(**{"รหัส": "C99-003", "สถานะ": "รอผู้เชี่ยวชาญ"}),
        sheet(**{"รหัส": "C99-004", "ผู้ตรวจ": "ก"}),
        sheet(**{"รหัส": "C99-005", "คำตอบ (ผู้เชี่ยวชาญ)": ""})))
    assert counts == {"approved": 1, "draft": 1, "held": 0, "skipped": 1}
    assert sorted(line.split(":")[0] for line in refused) == ["C99-004", "C99-005"]
    assert base.current("C99-001") is None and base.pending_release() == [("C99-001", 1)]
    base.release(base.pending_release(), "หัวหน้า")
    assert len(base.current("C99-001").evidence) == 2


def test_topics_documents_and_backup(base):
    base.set_topics([Topic("t", "หัวข้อ", ("คำ",))])
    base.add_document("doc", "doc", "ab" * 32, "data/documents/doc.pdf")
    assert base.topics() == [Topic("t", "หัวข้อ", ("คำ",))] and base.counts()["documents"] == 1
    assert current_revision(base.backup("test")) == SCHEMA_REVISION


def old_database(path):
    """A database as commit 9641095 created it: no Alembic table, with content."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "baseline", knowledge.ROOT / "migrations" / "knowledge" / "versions" / "0001_baseline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    c = sqlite3.connect(path)
    for statement in module.STATEMENTS:
        c.execute(statement)
    c.execute("INSERT INTO documents VALUES('d','เอกสาร','')")
    for faq_id, status, answer, reviewer in (("C01-001", "question", "", ""),
                                             ("P", "published", "ตอบ", "ข"),
                                             ("T", "poc_draft", "ร่าง", "")):
        c.execute("INSERT INTO faq_items VALUES(?,?,1)", (faq_id, "หมวด"))
        c.execute("INSERT INTO faq_search_metadata VALUES(?,?,?,?,?)",
                  (faq_id, '["อีกแบบ"]', "t", "a", "self"))
        row = c.execute(
            "INSERT INTO faq_versions(faq_id,version,question,answer_exact,applicability,status,"
            "author,reviewer,content_hash,created) VALUES(?,1,'คำถาม',?,?,?,'ก',?,'h','2026')",
            (faq_id, answer, '[["m",["yes"],"?"]]', status, reviewer)).lastrowid
        if answer:
            e = c.execute("INSERT INTO document_evidence(document,quote_exact,page_locator,hash) "
                          "VALUES('d','q','p','h')").lastrowid
            c.execute("INSERT INTO faq_references VALUES(?,?,0)", (row, e))
    c.commit()
    c.close()


def test_upgrade_keeps_existing_content_and_backs_up(tmp_path):
    old_database(tmp_path / "old.db")
    with pytest.raises(RuntimeError, match="upgrade"):
        KnowledgeBase(tmp_path / "old.db")
    saved = upgrade(tmp_path / "old.db")
    base = KnowledgeBase(tmp_path / "old.db")
    assert saved and current_revision(saved) is None  # the untouched original
    assert base.counts() | {"documents": 1} == {
        "documents": 1, "faq_items": 3, "faq_versions": 2, "evidence": 2, "releases": 1, "released": 1,
        "backlog": 1}
    assert base.current("P").status == "published" and base.current("T") is None
    assert base.current("T", preview=True).conditions == (Condition("m", ("yes",), "?"),)
    assert upgrade(tmp_path / "old.db") == ""  # already current
