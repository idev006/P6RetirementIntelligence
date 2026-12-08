"""No use without consent; nothing is kept before it; it can be withdrawn."""

import json
from datetime import date

from p6ri.adapters.line_api import LineConfig
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.sqlite_store import Database, SqliteQuestions, SqliteSessions
from p6ri.composition import build_gateway, build_line_bot
from p6ri.gateway.line import signature_of

TESTER = "U" + "1" * 32
QUESTION = "การจองห้องประชุมตัวอย่างทำอย่างไร"


def system(tmp_path, day=date(2026, 12, 8)):
    clock = FixedClock(day)
    database = Database(tmp_path / "q.db")
    log = SqliteQuestions(database, clock)
    sent = []
    bot = build_line_bot(tmp_path, build_gateway(clock=clock, questions=log,
                                                 sessions=SqliteSessions(database, clock)),
                         LineConfig("s", "t", (TESTER,)), lambda token, m: sent.append(m),
                         database=database, identities=log)

    def say(text, number=[0]):
        number[0] += 1
        body = json.dumps({"events": [{
            "type": "message", "webhookEventId": f"e{number[0]}-{day}", "timestamp": 1,
            "replyToken": "r", "source": {"type": "user", "userId": TESTER},
            "message": {"type": "text", "text": text}}]}).encode("utf-8")
        for message in bot.receive(body, signature_of(b"s", body))[1]:
            bot.process(message)
        return json.dumps(sent[-1], ensure_ascii=False)

    return say, log


def test_nothing_is_answered_or_kept_before_consent(tmp_path):
    say, log = system(tmp_path)
    for text in (QUESTION, "สวัสดี", "เริ่มใหม่"):
        reply = say(text)
        assert "หากยินยอม" in reply and "อ้างอิง 1:" not in reply
    assert "ใช้งานระบบนี้ไม่ได้" in say("ไม่ยินยอม") and "หากยินยอม" in say(QUESTION)
    assert log.history() == []


def test_consent_opens_the_bot_and_keeps_history_with_the_line_id(tmp_path):
    say, log = system(tmp_path)
    say(QUESTION)
    assert "เริ่มถามได้เลย" in say("ยินยอมครับ")
    assert "อ้างอิง" in say(QUESTION)
    say("เลขบัตร 1 1111 11111 11 1")
    say("เริ่มใหม่")  # does not take the consent back
    assert "อ้างอิง" in say(QUESTION)
    rows = log.history()
    assert [r[1] for r in rows] == [TESTER] * len(rows) and rows[1][3] == QUESTION
    assert "[DEMO-001 v1]" in rows[1][4] and rows[2][3] == "[ข้อความมีเลขประจำตัวหรือเบอร์โทร]"


def test_consent_outlives_the_conversation_and_can_be_withdrawn(tmp_path):
    say, log = system(tmp_path)
    say(QUESTION)
    say("ยินยอม")
    later, log = system(tmp_path, date(2027, 3, 1))  # the old conversation state is gone
    assert "อ้างอิง" in later(QUESTION)
    assert "ใช้งานระบบนี้ไม่ได้" in later("ถอนความยินยอม") and "หากยินยอม" in later(QUESTION)
    assert {r[1] for r in log.history()} == {""}


def test_a_person_can_be_erased(tmp_path):
    say, log = system(tmp_path)
    say(QUESTION)
    say("ยินยอม")
    say(QUESTION)
    assert log.forget_person(TESTER) == 2 and log.history() == []
