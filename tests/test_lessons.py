"""Learning from the conversation log: a person picks, staff accept, only then the bot knows the wording."""

from datetime import date

import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.sqlite_store import Database, SqliteQuestions
from p6ri.composition import build_gateway
from p6ri.domain.faq import SearchEntry
from p6ri.domain.lessons import doubtful, lessons
from test_knowledge_db import base  # noqa: F401

ASKED = "อยากยืมที่นั่งสมมติได้นานแค่ไหน"
DAY = "2026-12-09"


def turn(text, code, faq_ids="", conversation="c1"):
    return (DAY, conversation, text, code, faq_ids)


def test_a_question_followed_by_a_pick_is_a_lesson():
    [lesson] = lessons([turn(ASKED, "confirm"), turn("1", "unverified_preview", "A")], {})
    assert (lesson["text"], lesson["faq_id"], lesson["times"]) == (ASKED, "A", 1)


def test_a_membership_question_between_the_pick_and_the_answer_is_followed():
    rows = [turn(ASKED, "unsure"), turn("2", "missing:gpf_member"), turn("เป็น", "unverified_preview", "B")]
    assert [x["faq_id"] for x in lessons(rows, {})] == ["B"]


def test_no_lesson_without_a_pick_or_across_people():
    assert lessons([turn(ASKED, "confirm"), turn("เรื่องอื่นเลยนะ", "unverified_preview", "A")], {}) == []
    assert lessons([turn(ASKED, "confirm"), turn("1", "unverified_preview", "A", "c2")], {}) == []


def test_a_wording_the_faq_already_has_or_with_personal_data_is_not_offered():
    rows = [turn(ASKED, "confirm"), turn("1", "unverified_preview", "A")]
    assert lessons(rows, {"A": {ASKED.replace(" ", "")}}) == []
    private = "เลขบัตรของผมคือ 1234567890123 ยืมได้ไหม"
    assert lessons([turn(private, "confirm"), turn("1", "unverified_preview", "A")], {}) == []


def test_asking_much_the_same_again_marks_the_answer_as_doubtful():
    rows = [turn(ASKED, "unverified_preview", "A"), turn("ยืมที่นั่งสมมติได้นานแค่ไหนครับ", "no_match")]
    assert [x["faq_id"] for x in doubtful(rows)] == ["A"]


class Clock:
    def today(self):
        return date(2026, 12, 9)


@pytest.fixture
def desk(base, tmp_path):  # noqa: F811
    base.register(SearchEntry("C99-050", "ยืมเก้าอี้สมมติได้กี่วัน", ()), "หมวดทดสอบ", 2)
    questions = SqliteQuestions(Database(tmp_path / "state.db"), Clock())
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base, insight=questions)
    questions.record("c1", ASKED, "confirm", "", 365, "u-secret", "reply")
    questions.record("c1", "1", "unverified_preview", "C99-050", 365, "u-secret", "reply")

    def call(command, role="reviewer", **payload):
        return gateway.execute(command, payload, role=role)

    return base, call


def test_the_bot_learns_only_when_a_reviewer_accepts(desk):
    base, call = desk
    [lesson] = call("studio.lessons")["data"]["lessons"]
    assert ASKED not in base.phrasings().get("C99-050", [])
    assert call("studio.lesson", role="writer", key=lesson["key"], decision="accept", by="ก")["code"] == "forbidden"
    assert call("studio.lesson", key=lesson["key"], decision="accept", by="ผู้ตรวจ")["code"] == "ok"
    assert ASKED in base.phrasings()["C99-050"]
    assert call("studio.lessons")["data"]["lessons"] == []


def test_a_rejected_lesson_does_not_come_back(desk):
    base, call = desk
    key = call("studio.lessons")["data"]["lessons"][0]["key"]
    assert call("studio.lesson", key=key, decision="reject", by="ผู้ตรวจ")["code"] == "ok"
    assert call("studio.lessons")["data"]["lessons"] == []
    assert ASKED not in base.phrasings().get("C99-050", [])


def test_only_a_listed_lesson_can_be_accepted(desk):
    _, call = desk
    assert call("studio.lesson", key="ffffffffffffffff", decision="accept", by="ผู้ตรวจ")["code"] == "unknown"
    assert call("studio.lesson", key="x", decision="maybe", by="ผู้ตรวจ")["code"] == "bad_request"
    assert "u-secret" not in str(call("studio.lessons")["data"])
