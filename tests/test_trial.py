"""The usability-trial sandbox and the result summary. Nothing here touches real data."""

import csv
import io

import pytest

import trial
from p6ri.adapters.knowledge_db import KnowledgeBase
from p6ri.adapters.sqlite_store import Database
from p6ri.adapters.staff_store import SqliteStaff
from p6ri.composition import DATABASE_FILE, ai_policy
from test_knowledge_db import base  # noqa: F401


@pytest.fixture
def sandbox(base, tmp_path):  # noqa: F811
    target = tmp_path / "trial"
    return target, trial.prepare(target, base.path, ai_policy().models), base


def test_the_sandbox_is_a_copy_with_practice_material_and_its_own_accounts(sandbox):
    target, passwords, original = sandbox
    copy = KnowledgeBase(target / "knowledge.db")
    ids = {r["faq_id"] for r in copy.listing()}
    assert {"C99-010", "C99-001", "C99-005"} <= ids
    assert "C99-010" not in {r["faq_id"] for r in original.listing()}  # the original is untouched
    staff = SqliteStaff(Database(target / DATABASE_FILE))
    assert staff.check("ผู้ดำเนินการ", passwords["ผู้ดำเนินการ"]) == ("ผู้ดำเนินการ", "head")
    assert staff.check("ผู้ทดลอง 3", passwords["ผู้ทดลอง 3"]) == ("ผู้ทดลอง 3", "reviewer")
    assert len(passwords) == 1 + trial.PARTICIPANTS and len(set(passwords.values())) == len(passwords)
    assert passwords["ผู้ทดลอง 1"] in (target / "accounts.txt").read_text(encoding="utf-8")


def test_an_item_to_approve_was_written_by_someone_else_so_a_participant_can_approve_it(sandbox):
    target, _, _ = sandbox
    copy = KnowledgeBase(target / "knowledge.db")
    copy.review("C99-001", 1, "ผู้ทดลอง 1", "approve")  # raises if the same person
    assert copy.current("C99-001", preview=True) is not None


def test_a_sheet_is_made_for_every_person_and_task(sandbox):
    target, _, _ = sandbox
    rows = list(csv.DictReader(open(target / "observations.csv", encoding="utf-8-sig")))
    assert len(rows) == trial.PARTICIPANTS * len(trial.TASKS)
    assert list(rows[0]) == trial.HEADER


def sheet(per_person):
    out = io.StringIO()
    writer = csv.DictWriter(out, trial.HEADER)
    writer.writeheader()
    for n, (ok, seconds) in enumerate(per_person, 1):
        for task in trial.TASKS:
            writer.writerow({"ผู้เข้าร่วม": f"ผู้ทดลอง {n}", "งาน": task, "วินาที": seconds,
                             "ทำเองสำเร็จ (Y/N)": ok, "ขอความช่วยเหลือ (ครั้ง)": "0", "ข้อผิดพลาด (ครั้ง)": "0"})
    return out.getvalue()


def test_the_summary_judges_against_the_targets_and_ignores_empty_rows():
    report, met = trial.summarize(sheet([("Y", "120")] * 5))
    assert met and "ผ่าน" in report and "100%" in report
    report, met = trial.summarize(sheet([("Y", "120")] * 4 + [("N", "400")]))
    assert not met and "ทำเองสำเร็จรวม 80%" in report and "ไม่ผ่าน" in report
    report, met = trial.summarize(sheet([("Y", "300")] * 5))  # all finish but too slowly
    assert not met and "ไม่ผ่าน" in report
    assert not trial.summarize(sheet([("Y", "100")] * 3))[1]  # too few people
    assert trial.summarize(sheet([("", "")] * 5)) == ("ยังไม่มีผลบันทึกในตาราง", False)
