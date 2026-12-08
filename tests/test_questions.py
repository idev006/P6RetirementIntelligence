"""What is kept about a conversation, and for how long."""

from datetime import date

from p6ri.adapters.config_store import InMemoryConfigStore
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.sqlite_store import Database, SqliteQuestions
from p6ri.composition import build_gateway
from p6ri.domain.theme import SYSTEM_ADMIN


def system(tmp_path, day=date(2026, 12, 8), store=None):
    log = SqliteQuestions(Database(tmp_path / "q.db"), FixedClock(day))
    return build_gateway(clock=FixedClock(day), questions=log, config_store=store), log


def agreed(tmp_path, day=date(2026, 12, 8), store=None):
    gateway, log = system(tmp_path, day, store)
    gateway.chat("u", "ยินยอม")
    return gateway, log


def texts(log):
    return [row[2] for row in log.rows()]


def test_question_outcome_and_reply_are_kept(tmp_path):
    gateway, log = agreed(tmp_path)
    gateway.chat("u", "การจองห้องประชุมตัวอย่างทำอย่างไร")
    gateway.chat("u", "เรื่องที่ไม่มีในระบบเลย")
    _, first, second = log.rows()
    assert first[2] == "การจองห้องประชุมตัวอย่างทำอย่างไร" and first[4] == "DEMO-001"
    assert second[4] == "" and first[1] == second[1] and log.history()[2][4]


def test_long_numbers_are_masked(tmp_path):
    gateway, log = agreed(tmp_path)
    gateway.chat("u", "ตำแหน่งเลขที่ 12345 ถามเรื่องจองห้อง")
    assert texts(log)[-1] == "ตำแหน่งเลขที่ [ตัวเลข] ถามเรื่องจองห้อง"


def test_old_history_is_removed_and_recording_can_be_off(tmp_path):
    store = InMemoryConfigStore()
    agreed(tmp_path, store=store)[0].chat("u", "คำถามเก่า")
    later, log = agreed(tmp_path, date(2028, 6, 1), store)
    later.chat("u", "คำถามใหม่")
    assert "คำถามเก่า" not in texts(log) and "คำถามใหม่" in texts(log)
    later.execute("config.set", {"questions.keep": "false"}, role=SYSTEM_ADMIN)
    count = len(log.rows())
    later.chat("u", "ไม่ต้องจด")
    assert len(log.rows()) == count and log.erase() == count and log.rows() == []


def test_the_requirement_can_be_switched_off_by_an_administrator(tmp_path):
    gateway, log = system(tmp_path)
    assert gateway.chat("u", "สวัสดี")["code"] == "consent_needed"
    gateway.execute("config.set", {"privacy.consent_flow": "false"}, role=SYSTEM_ADMIN)
    assert gateway.chat("u", "สวัสดี")["code"] == "greeting" and len(log.rows()) == 1


def test_no_gate_when_nothing_is_recorded():
    assert build_gateway().chat("u", "สวัสดี")["code"] == "greeting"
