"""D-04: state survives a restart; each event is answered at most once."""

import json
import sqlite3
import time
from dataclasses import replace
from datetime import date

import pytest

from p6ri.adapters.line_api import LineConfig
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.sqlite_store import (Database, SqliteInbox, SqliteOutbox, SqliteSessions,
                                        StaleSession)
from p6ri.composition import build_gateway, build_line_bot, pseudonym_key
from p6ri.gateway.line import signature_of
from p6ri.presentation.view import blocks
from uc_fixture import repository

CLOCK = FixedClock(date(2026, 12, 8))
TESTER = "U" + "0" * 32
CONFIG = LineConfig("test-secret", "test-token", (TESTER,))


def start(tmp_path, sent, fail=False):
    """A fresh process: only the files on disk are shared."""
    database = Database(tmp_path / "state.db")
    gateway = build_gateway(repository(), CLOCK, sessions=SqliteSessions(database, CLOCK))

    def reply(token, messages):
        if fail:
            raise TimeoutError()
        sent.append((token, messages))

    return build_line_bot(tmp_path, gateway, CONFIG, reply, database), database, gateway


def body(text, event_id):
    return json.dumps({"events": [{
        "type": "message", "webhookEventId": event_id, "timestamp": 1, "replyToken": event_id,
        "source": {"type": "user", "userId": TESTER},
        "message": {"type": "text", "text": text}}]}).encode("utf-8")


def deliver(bot, text, event_id):
    payload = body(text, event_id)
    status, messages = bot.receive(payload, signature_of(b"test-secret", payload))
    for message in messages:
        bot.process(message)
    return status, len(messages)


def test_conversation_and_dedupe_survive_a_restart(tmp_path):
    sent = []
    bot, _, _ = start(tmp_path, sent)
    deliver(bot, "สมาชิกกู้เงินจากกองทุนได้ไหม", "e1")
    restarted, _, _ = start(tmp_path, sent)
    assert deliver(restarted, "สมาชิกกู้เงินจากกองทุนได้ไหม", "e1") == (200, 0)  # redelivery
    deliver(restarted, "เป็น", "e2")
    assert "[สมมติ] GPF-LOAN" in json.dumps(sent[-1], ensure_ascii=False)


def test_message_text_and_token_are_erased_after_processing(tmp_path):
    bot, _, _ = start(tmp_path, [])
    deliver(bot, "บำนาญคืออะไร", "e1")
    rows = sqlite3.connect(tmp_path / "state.db").execute(
        "SELECT status, text, reply_token FROM inbox").fetchall()
    assert rows == [("processed", None, None)]


def test_personal_data_never_reaches_the_database(tmp_path):
    sent = []
    bot, database, _ = start(tmp_path, sent)
    payload = body("เบอร์ผม 081-234-5678", "e1")
    bot.receive(payload, signature_of(b"test-secret", payload))  # stored, not yet processed
    raw = (tmp_path / "state.db").read_bytes()
    assert "081".encode() + b"-234" not in raw
    bot.process(SqliteInbox(database).recover()[0])
    assert "กรุณาอย่าส่ง" in json.dumps(sent[0], ensure_ascii=False)


def test_unanswered_messages_are_recovered_or_expired(tmp_path):
    bot, database, _ = start(tmp_path, [])
    payload = body("บำนาญคืออะไร", "e1")
    bot.receive(payload, signature_of(b"test-secret", payload))
    inbox = SqliteInbox(database)
    assert [m.event_id for m in inbox.recover()] == ["e1"]
    assert inbox.recover(now=time.time() + 120) == []  # the reply token is too old


def test_uncertain_delivery_is_not_resent(tmp_path):
    bot, database, _ = start(tmp_path, [], fail=True)
    deliver(bot, "บำนาญคืออะไร", "e1")
    assert SqliteOutbox(database).status("e1") == "uncertain"
    assert not SqliteOutbox(database).begin("e1")


def test_concurrent_session_write_is_detected(tmp_path):
    sessions = SqliteSessions(Database(tmp_path / "s.db"), CLOCK)
    first, second = sessions.get("u"), sessions.get("u")
    sessions.save("u", replace(first, topic="a"))
    with pytest.raises(StaleSession):
        sessions.save("u", replace(second, topic="b"))
    assert sessions.get("u").topic == "a"


def test_session_round_trip_keeps_types(tmp_path):
    database = Database(tmp_path / "s.db")
    gateway = build_gateway(repository(), CLOCK, sessions=SqliteSessions(database, CLOCK))
    gateway.chat("u", "บำนาญคืออะไร")
    follow = gateway.chat("u", "แล้วต้องทำอะไรต่อ")
    assert [a["faq_id"] for a in follow["answers"]] == ["PEN-PROC"] and blocks(follow)


def test_old_sessions_are_purged_at_start(tmp_path):
    database = Database(tmp_path / "s.db")
    gateway = build_gateway(repository(), CLOCK, sessions=SqliteSessions(database, CLOCK))
    gateway.chat("u", "บำนาญคืออะไร")
    assert SqliteSessions(database, FixedClock(date(2027, 2, 1))).get("u").topic == ""


def test_pseudonym_key_is_created_once_in_env(tmp_path):
    (tmp_path / ".env").write_text("A=1", encoding="utf-8")
    first = pseudonym_key(tmp_path)
    assert pseudonym_key(tmp_path) == first and len(first) == 32
    assert (tmp_path / ".env").read_text(encoding="utf-8").startswith("A=1\n")
