"""D-19: one person may approve an AI draft, but only after opening the evidence and answering the serious
observations of the AI reviewer. All content is made up."""

from p6ri.domain.publication import AI_DRAFT_AUTHOR
from test_knowledge_db import base  # noqa: F401
from test_studio import desk, new_item  # noqa: F401

HIGH = {"severity": "high", "type": "missing_condition", "problem": "ตกเงื่อนไขอายุ 60 ปี", "look_at": "ข้อ 2"}
MEDIUM = {"severity": "medium", "type": "unclear", "problem": "ถ้อยคำกำกวม", "look_at": "ข้อ 3"}


def draft(base, call, **over):  # noqa: F811
    code = new_item(call, by=AI_DRAFT_AUTHOR, **over)["data"]["id"]
    return code


def test_findings_are_kept_per_version_once_and_shown_with_the_item(desk):  # noqa: F811
    base, _, call = desk
    code = draft(base, call)
    assert base.add_findings(code, 1, [HIGH, MEDIUM, {"severity": "bogus", "problem": "x"}]) == 2
    assert base.add_findings(code, 1, [HIGH]) == 0  # the same observation is not kept twice
    shown = call("studio.get", id=code)["data"]["item"]["findings"]
    assert [f["severity"] for f in shown] == ["high", "medium"] and shown[0]["resolved_at"] == ""


def test_an_ai_draft_is_approved_only_after_the_evidence_is_opened_and_high_findings_are_answered(desk):  # noqa: F811
    base, _, call = desk
    code = draft(base, call)
    base.add_findings(code, 1, [HIGH, MEDIUM])
    approve = lambda who="ข": call("studio.approve", role="reviewer", id=code, version=1, by=who)  # noqa: E731

    assert approve()["code"] == "evidence_not_opened"
    assert call("studio.open_evidence", role="reviewer", id=code, version=1, by="ข")["code"] == "ok"
    assert approve("ค")["code"] == "evidence_not_opened"  # opening counts for the person who opened it, not for anyone
    assert approve()["code"] == "high_open"

    high = base.findings(code, 1)[0]["id"]
    assert call("studio.resolve", role="reviewer", finding=high, by="ข", resolution="")["code"] == "no_resolution"
    assert call("studio.resolve", role="reviewer", finding=high, by="ข", resolution="x" * 501)["code"] == "too_long"
    assert call("studio.resolve", role="reviewer", finding=9999, by="ข", resolution="แก้แล้ว")["code"] == "unknown"
    assert call("studio.resolve", role="reviewer", finding=high, by="ข", resolution="ผู้ใช้กลุ่มนี้ไม่เกี่ยวกับอายุ")["code"] == "ok"
    assert approve()["code"] == "ok"  # the medium observation did not need an answer
    assert call("studio.get", id=code)["data"]["item"]["stage"] == "reviewed"
    resolved = base.findings(code, 1)[0]
    assert resolved["resolved_by"] == "ข" and resolved["resolution"].startswith("ผู้ใช้")


def test_a_writer_cannot_record_viewing_or_resolve_and_giving_back_needs_nothing(desk):  # noqa: F811
    base, _, call = desk
    code = draft(base, call)
    base.add_findings(code, 1, [HIGH])
    finding = base.findings(code, 1)[0]["id"]
    assert call("studio.open_evidence", role="writer", id=code, version=1, by="ก")["code"] == "forbidden"
    assert call("studio.resolve", role="writer", finding=finding, by="ก", resolution="x")["code"] == "forbidden"
    assert call("studio.return", role="reviewer", id=code, version=1, by="ข")["code"] == "ok"  # no conditions to send it back


def test_the_other_program_drafts_are_still_blocked_and_a_new_version_needs_its_own_look(desk):  # noqa: F811
    base, _, call = desk
    machine = new_item(call, by="AI-คัดตัวบท")["data"]["id"]
    assert "บันทึก" in call("studio.approve", role="reviewer", id=machine, version=1, by="ข")["text"]
    code = draft(base, call)
    call("studio.open_evidence", role="reviewer", id=code, version=1, by="ข")
    base.add_findings(code, 1, [MEDIUM])
    assert call("studio.approve", role="reviewer", id=code, version=1, by="ข")["code"] == "ok"
    assert base.evidence_opened(code, 1, "ข") and not base.evidence_opened(code, 2, "ข")


def test_the_queue_lists_ai_drafts_with_the_most_serious_open_findings_first(desk):  # noqa: F811
    base, _, call = desk
    calm = draft(base, call, question="คำถามสงบสมมติ")
    risky = draft(base, call, question="คำถามเสี่ยงสมมติ")
    base.add_findings(calm, 1, [MEDIUM])
    base.add_findings(risky, 1, [HIGH, MEDIUM])
    queue = call("studio.queue", role="writer")["data"]
    assert queue["total"] == 2 and [r["faq_id"] for r in queue["rows"]] == [risky, calm]
    assert (queue["rows"][0]["high"], queue["rows"][0]["medium"], queue["rows"][0]["findings"]) == (1, 1, 2)
    base.resolve_finding(base.findings(risky, 1)[0]["id"], "ข", "แก้แล้ว")
    assert call("studio.queue", role="writer")["data"]["rows"][0]["high"] == 0  # answered ones no longer count as open
    assert call("studio.queue", role="writer", page=0)["code"] == "bad_request"
