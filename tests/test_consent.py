"""The real LINE id is stored only for users who agree, and can be withdrawn."""

import json
from datetime import date

from p6ri.adapters.line_api import LineConfig
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.sqlite_store import Database, SqliteQuestions
from p6ri.composition import build_gateway, build_line_bot
from p6ri.gateway.line import signature_of

TESTER = "U" + "1" * 32
QUESTION = "การจองห้องประชุมตัวอย่างทำอย่างไร"


def system(tmp_path):
    clock = FixedClock(date(2026, 12, 8))
    log = SqliteQuestions(Database(tmp_path / "q.db"), clock)
    sent = []
    bot = build_line_bot(tmp_path, build_gateway(clock=clock, questions=log),
                         LineConfig("s", "t", (TESTER,)), lambda token, m: sent.append(m),
                         identities=log)

    def say(text, number=[0]):
        number[0] += 1
        body = json.dumps({"events": [{
            "type": "message", "webhookEventId": f"e{number[0]}", "timestamp": 1, "replyToken": "r",
            "source": {"type": "user", "userId": TESTER},
            "message": {"type": "text", "text": text}}]}).encode("utf-8")
        for message in bot.receive(body, signature_of(b"s", body))[1]:
            bot.process(message)
        return json.dumps(sent[-1], ensure_ascii=False)

    return say, log


def ids(log):
    return [row[5] for row in log.rows_with_identity()]


def test_nothing_identifies_a_user_who_has_not_agreed(tmp_path):
    say, log = system(tmp_path)
    first = say(QUESTION)
    assert "ถ้ายินยอม" in first and '"ไม่ยินยอม"' in first
    say(QUESTION)
    assert ids(log) == [""] and TESTER not in str(log.rows_with_identity())


def test_agreeing_links_later_messages_and_withdrawing_unlinks_all(tmp_path):
    say, log = system(tmp_path)
    say(QUESTION)
    say(QUESTION)
    say("ยินยอมครับ")
    say(QUESTION)
    assert ids(log) == ["", TESTER, TESTER]
    say("เริ่มใหม่")  # does not take the consent back
    say(QUESTION)  # told again, so this one is not kept
    say(QUESTION)
    assert ids(log)[-1] == TESTER
    say("ถอนความยินยอม")
    say(QUESTION)
    assert set(ids(log)) == {""}


def test_a_person_can_be_erased(tmp_path):
    say, log = system(tmp_path)
    say(QUESTION)
    say("ยินยอม")
    say(QUESTION)
    assert log.forget_person(TESTER) == 2 and ids(log) == []
