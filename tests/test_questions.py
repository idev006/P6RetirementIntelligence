"""Keeping what users ask, without keeping who they are."""

from datetime import date

from p6ri.adapters.config_store import InMemoryConfigStore
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.sqlite_store import Database, SqliteQuestions
from p6ri.composition import build_gateway
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.presentation import view


def system(tmp_path, day=date(2026, 12, 8), store=None):
    store = store or InMemoryConfigStore()
    build_gateway(config_store=store).execute("config.set", {"privacy.consent_flow": "true"},
                                              role=SYSTEM_ADMIN)
    log = SqliteQuestions(Database(tmp_path / "q.db"), FixedClock(day))
    return build_gateway(clock=FixedClock(day), questions=log, config_store=store), log


def test_question_and_outcome_are_kept_without_the_user(tmp_path):
    gateway, log = system(tmp_path)
    gateway.chat("user-secret-key", "สวัสดี")  # the notice comes with this one
    gateway.chat("user-secret-key", "การจองห้องประชุมตัวอย่างทำอย่างไร")
    gateway.chat("user-secret-key", "เรื่องที่ไม่มีในระบบเลย")
    first, second = log.rows()
    assert first[2:] == ("การจองห้องประชุมตัวอย่างทำอย่างไร", first[3], "DEMO-001")
    assert second[4] == "" and first[1] == second[1] and "user-secret-key" not in str(log.rows())


def test_personal_numbers_are_never_stored(tmp_path):
    gateway, log = system(tmp_path)
    gateway.chat("u", "สวัสดี")
    gateway.chat("u", "เลขบัตรผม 1 1111 11111 11 1")
    gateway.chat("u", "ตำแหน่งเลขที่ 12345 ถามเรื่องจองห้อง")
    texts = [row[2] for row in log.rows()]
    assert texts == ["[ข้อความมีเลขประจำตัวหรือเบอร์โทร]", "ตำแหน่งเลขที่ [ตัวเลข] ถามเรื่องจองห้อง"]


def test_old_questions_are_removed_and_recording_can_be_off(tmp_path):
    store = InMemoryConfigStore()
    gateway, log = system(tmp_path, store=store)
    gateway.chat("u", "สวัสดี")
    gateway.chat("u", "คำถามเก่า")
    later, log = system(tmp_path, date(2028, 6, 1), store)
    later.chat("u", "สวัสดี")
    later.chat("u", "คำถามใหม่")
    assert [row[2] for row in log.rows()] == ["คำถามใหม่"]
    later.execute("config.set", {"questions.keep": "false"}, role=SYSTEM_ADMIN)
    later.chat("u", "ไม่ต้องจด")
    assert len(log.rows()) == 1 and log.erase() == 1 and log.rows() == []


def test_user_is_told_once_per_conversation_and_that_message_is_not_kept(tmp_path):
    gateway, log = system(tmp_path)
    first = gateway.chat("u", "การจองห้องประชุมตัวอย่างทำอย่างไร")
    assert "บันทึก" in first["data"]["notice"] and "365" in first["data"]["notice"] and log.rows() == []
    assert view.components(first)[0].text == first["data"]["notice"]
    assert "notice" not in gateway.chat("u", "สวัสดี")["data"] and len(log.rows()) == 1
    gateway.chat("u", "เริ่มใหม่")
    assert "notice" in gateway.chat("u", "สวัสดี")["data"]  # a new conversation is told again
    assert "notice" in gateway.chat("another", "สวัสดี")["data"]


def test_no_notice_when_nothing_is_recorded():
    assert "notice" not in build_gateway().chat("u", "สวัสดี")["data"]
