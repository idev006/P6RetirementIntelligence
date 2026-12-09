"""Questions nobody answered (SU25): grouped, matched to FAQs, and never tied to a person."""

import json
from datetime import date, timedelta

import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.sqlite_store import Database, SqliteQuestions
from p6ri.composition import build_gateway
from p6ri.domain.faq import SearchEntry
from p6ri.domain.insight import GROUP_AT, group, similarity
from test_knowledge_db import base  # noqa: F401


class Clock:
    def __init__(self):
        self.now = date(2026, 12, 9)

    def today(self):
        return self.now


@pytest.fixture
def desk(base, tmp_path):  # noqa: F811
    clock = Clock()
    questions = SqliteQuestions(Database(tmp_path / "state.db"), clock)
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base, insight=questions)

    def ask(role="writer", **payload):
        return gateway.execute("studio.unmet", payload, role=role)

    def log(text, code="no_match", user="u-secret-key", days_ago=0):
        clock.now = date(2026, 12, 9) - timedelta(days=days_ago)
        questions.record("c1", text, code, "", 365, user, "reply")
        clock.now = date(2026, 12, 9)

    return base, questions, ask, log


def test_similar_questions_are_one_group_and_the_most_asked_comes_first():
    rows = [("2026-12-01", "ขอยืมเก้าอี้ได้กี่วัน")] * 3 + [("2026-12-05", "ยืมเก้าอี้ได้กี่วันครับ"),
                                                          ("2026-12-02", "ซื้อสลากกินแบ่งที่ไหน")]
    groups = group(rows)
    assert [g["count"] for g in groups] == [4, 1] and groups[0]["last"] == "2026-12-05"
    assert similarity("ขอยืมเก้าอี้ได้กี่วัน", "ซื้อสลากกินแบ่งที่ไหน") < GROUP_AT


def test_only_the_question_of_a_message_with_a_control_word_is_kept():
    rows = [("2026-12-09", "คำถามต่อไป\nหลังเกษียณแล้วเบิกค่าเล่าเรียนบุตรได้หรือไม่"),
            ("2026-12-09", "หลังเกษียณแล้วเบิกค่าเล่าเรียนบุตรได้หรือไม่")]
    [only] = group(rows)
    assert only["count"] == 2 and only["examples"] == ["หลังเกษียณแล้วเบิกค่าเล่าเรียนบุตรได้หรือไม่"]
    assert "คำถามต่อไป" not in only["text"]


def test_a_group_names_the_closest_faq_so_staff_look_there_before_writing_a_new_one(desk):
    base, _, ask, log = desk
    base.register(SearchEntry("C99-050", "ยืมเก้าอี้สมมติได้กี่วัน", ()), "หมวดทดสอบ", 2)
    log("ขอยืมเก้าอี้สมมติได้กี่วัน")
    log("ซื้อสลากกินแบ่งที่ไหน")
    groups = ask()["data"]["groups"]
    by_text = {g["text"]: g for g in groups}
    assert by_text["ขอยืมเก้าอี้สมมติได้กี่วัน"]["match"]["faq_id"] == "C99-050"
    assert by_text["ซื้อสลากกินแบ่งที่ไหน"]["match"] is None


def test_nothing_that_says_who_asked_is_returned(desk):
    _, questions, ask, log = desk
    questions.consent("u-secret-key", "U1234567890abcdef")
    log("ขอยืมเก้าอี้ได้กี่วัน")
    sent = json.dumps(ask()["data"], ensure_ascii=False) + ask(kind="unsure")["text"]
    assert "u-secret-key" not in sent and "U1234567890abcdef" not in sent and "reply" not in sent


def test_the_window_and_the_kind_decide_what_is_listed(desk):
    _, _, ask, log = desk
    log("เรื่องใหม่ที่ถามเมื่อวาน", days_ago=1)
    log("เรื่องเก่ามากที่ถามเมื่อนานแล้ว", days_ago=60)
    log("ไม่แน่ใจว่าหมายถึงข้อไหนกันแน่", code="ambiguous")
    log("คำตอบปกติ", code="answer")
    assert [g["text"] for g in ask(days=30)["data"]["groups"]] == ["เรื่องใหม่ที่ถามเมื่อวาน"]
    assert len(ask(days=90)["data"]["groups"]) == 2
    assert [g["text"] for g in ask(kind="unsure")["data"]["groups"]] == ["ไม่แน่ใจว่าหมายถึงข้อไหนกันแน่"]


def test_who_may_look_and_what_is_a_bad_request(desk):
    _, _, ask, log = desk
    log("คำถามหนึ่ง")
    assert ask(role="")["code"] == "forbidden" and ask(role="stranger")["code"] == "forbidden"
    for bad in ({"days": "0"}, {"days": "999"}, {"days": "abc"}, {"kind": "all"}):
        assert ask(**bad)["code"] == "bad_request", bad
    assert ask()["code"] == "ok"
