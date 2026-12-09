"""The automatic checks of what the daily job did: they must catch each kind of fault. All content is made up."""

from datetime import date

import verify_daily as verify

from p6ri.adapters.sqlite_store import Database, SqliteJobRuns
from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry
from p6ri.domain.publication import AI_DRAFT_AUTHOR, MACHINE_AUTHOR
from test_knowledge_db import base  # noqa: F401

DOCUMENT = {"d1": "ระเบียบสมมติ ข้อ 1 ยืมเก้าอี้ได้ครั้งละ 7 วัน และต้องคืนที่ห้องพัสดุ"}
ANSWER = "ยืมเก้าอี้ได้ครั้งละ 7 วัน"


def draft(base, quote="ยืมเก้าอี้ได้ครั้งละ 7 วัน", answer=ANSWER, faq_id="C99-001"):  # noqa: F811
    if not any(d == "d1" for d, _ in base.documents()):
        base.add_document("d1", "เอกสารสมมติ", "0" * 64, "none")
    base.register(SearchEntry(faq_id, "ยืมเก้าอี้สมมติได้กี่วัน", ()), "หมวดทดสอบ", 1)
    base.add_version(FaqVersion(faq_id, 0, answer, (Evidence("เอกสารสมมติ", "ข้อ 1", quote, False),), "draft", date.min, None),
                     "ยืมเก้าอี้สมมติได้กี่วัน", AI_DRAFT_AUTHOR)


def levels(issues):
    return [i.level for i in issues]


def test_a_sound_ai_draft_passes_and_each_fault_is_caught(base):  # noqa: F811
    draft(base)
    assert "FAIL" not in levels(verify.check_what_it_wrote_is_sound(base, DOCUMENT))

    base.register(SearchEntry("C99-002", "คำถามที่สอง", ()), "หมวดทดสอบ", 1)
    draft(base, quote="ยืมเก้าอี้ได้ครั้งละ 30 วัน", answer="ยืมเก้าอี้ได้ครั้งละ 30 วัน", faq_id="C99-002")  # quote not in the document
    bad = [i.text for i in verify.check_what_it_wrote_is_sound(base, DOCUMENT) if i.level == "FAIL"]
    assert any("C99-002" in t and "not in" in t for t in bad) and not any("C99-001" in t for t in bad)

    draft(base, answer="ยืมเก้าอี้ได้ครั้งละ 9 วัน", faq_id="C99-003")  # a number the quote does not have
    assert any("C99-003" in i.text and "numbers" in i.text for i in verify.check_what_it_wrote_is_sound(base, DOCUMENT))
    assert any("no text to check" in i.text for i in verify.check_what_it_wrote_is_sound(base, {}))  # without the document, no PASS


def test_a_decision_in_the_name_of_a_program_is_caught(base):  # noqa: F811
    draft(base)
    base.review("C99-001", 1, MACHINE_AUTHOR, "approve")  # the database lets any other name review; the check must not
    assert any("name of a program" in i.text for i in verify.check_what_it_wrote_is_sound(base, DOCUMENT))


def test_the_job_may_write_versions_but_not_approve_release_hold_or_add_documents(base):  # noqa: F811
    draft(base)
    assert levels(verify.check_the_job_stayed_inside_its_limits(base, "2000-01-01T00:00:00")) == ["PASS"]  # writing a version is allowed
    base.review("C99-001", 1, "ผู้ตรวจ", "approve")
    assert levels(verify.check_the_job_stayed_inside_its_limits(base, "2000-01-01T00:00:00")) == ["FAIL"]
    assert levels(verify.check_the_job_stayed_inside_its_limits(base, "2999-01-01T00:00:00")) == ["PASS"]  # outside the window
    base.hold("C99-001", "suspended", "ใครสักคน")
    assert "hold" in verify.check_the_job_stayed_inside_its_limits(base, "2000-01-01T00:00:00")[0].text
    base.add_document("d2", "เอกสารที่สอง", "1" * 64, "none", actor="งาน")
    assert "add_document" in verify.check_the_job_stayed_inside_its_limits(base, "2000-01-01T00:00:00")[0].text


def test_git_must_not_move_during_the_job(base):  # noqa: F811
    assert levels(verify.check_the_job_stayed_inside_its_limits(base, "2999-01-01", "abc12345", "abc12345")) == ["PASS", "PASS"]
    assert levels(verify.check_the_job_stayed_inside_its_limits(base, "2999-01-01", "abc12345", "def67890")) == ["PASS", "FAIL"]


def test_the_records_of_a_round_must_exist_and_have_their_parts(tmp_path):
    runs = SqliteJobRuns(Database(tmp_path / "state.db"))
    assert verify.check_the_records_exist(runs, "2026-12-10", tmp_path)[0].level == "FAIL"  # nothing recorded
    run = runs.start("daily", "schedule", "ตัวตั้งเวลา", "2026-12-10T06:00:00")
    runs.finish(run, True, "เตรียม 3 ข้อ", "2026-12-10T06:00:20")
    out = tmp_path / "data" / "daily" / "2026-12-10"
    out.mkdir(parents=True)
    assert levels(verify.check_the_records_exist(runs, "2026-12-10", tmp_path)) == ["PASS", "FAIL", "FAIL"]  # no report, no steps
    (out / "REPORT.md").write_text("## บอตไม่พบ FAQ ที่ตรง\n## คำถามในแคตตาล็อกที่ยังไม่มีคำตอบ\n## เตรียมให้ AI ร่าง: 3", encoding="utf-8")
    (out / "AI_STEPS.md").write_text("# AI_STEPS\n\nผล: **ไม่มีชุดรอ**", encoding="utf-8")
    assert set(levels(verify.check_the_records_exist(runs, "2026-12-10", tmp_path))) == {"PASS"}
    (out / "REPORT.md").write_text("## บอตไม่พบ FAQ ที่ตรง\nหมายเลข 1234567890123", encoding="utf-8")
    texts = [i.text for i in verify.check_the_records_exist(runs, "2026-12-10", tmp_path) if i.level == "FAIL"]
    assert any("lacks" in t for t in texts) and any("ID number" in t for t in texts)
    (out / "REPORT.md").write_text("## บอตไม่พบ FAQ ที่ตรง\n## คำถามในแคตตาล็อกที่ยังไม่มีคำตอบ\n## เตรียมให้ AI ร่าง: 3", encoding="utf-8")
    (out / "AI_STEPS.md").unlink()
    assert "FAIL" in levels(verify.check_the_records_exist(runs, "2026-12-10", tmp_path))
    assert "FAIL" not in levels(verify.check_the_records_exist(runs, "2026-12-10", tmp_path, need_ai_steps=False))  # a round of the system alone
