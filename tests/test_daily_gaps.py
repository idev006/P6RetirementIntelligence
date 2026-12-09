"""The daily round of unanswered questions: what it collects and that it reads no identity. All content is made up."""

import daily_gaps as daily

from p6ri.adapters.sqlite_store import Database, SqliteQuestions
from p6ri.composition import BangkokClock
from p6ri.domain.faq import SearchEntry
from test_knowledge_db import base  # noqa: F401


def test_unanswered_questions_are_grouped_with_the_closest_faq_and_carry_no_user_key(base, tmp_path):  # noqa: F811
    base.register(SearchEntry("C99-001", "เบิกค่าเล่าเรียนบุตรได้จนอายุเท่าไร", ()), "หมวดทดสอบ", 1)
    questions = SqliteQuestions(Database(tmp_path / "state.db"), BangkokClock())
    for text, code in [("เบิกค่าเล่าเรียนบุตรได้จนอายุเท่าไหร่", "no_match"), ("เบิกค่าเล่าเรียนบุตรได้จนอายุเท่าไหร่", "no_match"),
                       ("เรื่องที่ไม่มีใครเคยถามมาก่อนเลย", "no_match"), ("ถามเรื่องที่ตอบได้", "answered")]:
        questions.record("conv", text, code, "", 30, user_key="SECRET-USER-KEY")
    found = daily.collect_unmet(base, questions, 1)
    assert found["no_faq"]["total"] == 3 and len(found["no_faq"]["groups"]) == 2  # the answered one is not listed
    top = found["no_faq"]["groups"][0]
    assert top["match"]["faq_id"] == "C99-001"
    assert "SECRET-USER-KEY" not in str(found)  # only the text, never who asked
    text = daily.report("2026-12-09", found, daily.open_by_category(base), 40, [])
    assert "รายงานคำถามที่ยังไม่มีคำตอบ" in text and "ไม่มีข้อมูลที่บอกว่าใครถาม" in text and "SECRET" not in text
