"""POC checks that no earlier test covered (ssot/poc.yaml). All content is made up."""

from p6ri.adapters.knowledge_db import SCHEMA_REVISION

import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository, current_revision
from p6ri.adapters.memory import InMemorySessions
from p6ri.adapters.sqlite_store import Database, SqliteSessions
from p6ri.composition import build_gateway
from p6ri.domain.faq import Condition
from p6ri.infrastructure.migrate import upgrade
from test_knowledge_db import CLOCK, QUESTION, approve, ask, base, old_database  # noqa: F401

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")


def schema(path):
    c = sqlite3.connect(path)
    try:
        tables = sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")
                        if r[0] != "alembic_version")
        return tables, c.execute("SELECT COUNT(*) FROM faq_versions").fetchone()[0]
    finally:
        c.close()


def test_failed_migration_leaves_the_database_as_it_was(tmp_path):
    path = tmp_path / "old.db"
    old_database(path)
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE audit_events(x)")  # makes a late step of 0002 fail
    c.commit()
    c.close()
    before = schema(path)
    with pytest.raises(Exception, match="audit_events"):
        upgrade(path)
    assert schema(path) == before and current_revision(path) in (None, "0001")
    c = sqlite3.connect(path)
    c.execute("DROP TABLE audit_events")
    c.commit()
    c.close()
    upgrade(path)
    assert current_revision(path) == SCHEMA_REVISION


def test_backup_restores_to_a_new_place_with_the_same_answers(base, tmp_path):  # noqa: F811
    base.release([("A", approve(base))], "หัวหน้า")
    saved = base.backup("drill")
    base.release([("A", approve(base, "ฉบับหลังสำรอง"))], "หัวหน้า")
    restored = tmp_path / "other" / "restored.db"
    restored.parent.mkdir()
    shutil.copy(saved, restored)
    assert ask(KnowledgeBase(restored)) == ["คำตอบสมมติ"] and ask(base) == ["ฉบับหลังสำรอง"]


class Recorder:
    def __init__(self):
        self.sizes = []

    def choose(self, question, candidates):
        self.sizes.append(len(question) + sum(len(c.question) for c in candidates))
        return None


def conversation(base, sessions, chooser=None):  # noqa: F811
    return build_gateway(KnowledgeRepository(base), CLOCK, sessions=sessions, chooser=chooser)


def answers(reply):
    return [a["text"] for a in reply["answers"]]


@pytest.mark.parametrize("turns", [10, 50, 100])
def test_long_dialogue_keeps_facts_and_what_ai_receives_does_not_grow(base, turns):  # noqa: F811
    base.release([("A", approve(base, conditions=(MEMBER,)))], "หัวหน้า")
    recorder = Recorder()
    gateway = conversation(base, InMemorySessions(), recorder)
    assert answers(gateway.chat("u", QUESTION)) == []  # asks about membership first
    gateway.chat("u", "เป็น")
    for _ in range(turns):
        gateway.chat("u", "ห้องประชุมตัวอย่างเป็นอย่างไร")
        assert answers(gateway.chat("u", QUESTION)) == ["คำตอบสมมติ"]
    assert len(set(recorder.sizes)) <= 1  # no history is sent: tokens do not grow
    assert answers(gateway.chat("other", QUESTION)) == []  # another user is not affected


def test_one_request_id_follows_the_request_and_logs_hold_no_user_text(base, caplog):  # noqa: F811
    caplog.set_level("INFO")
    gateway = conversation(base, InMemorySessions())
    assert gateway.chat("user-key", "ข้อความลับของผู้ใช้", request_id="event-1")["request_id"] == "event-1"
    assert gateway.chat("user-key", "อีกข้อความ")["request_id"] not in ("", "event-1")
    assert "request=event-1 command=chat" in caplog.text
    assert "ข้อความลับ" not in caplog.text and "user-key" not in caplog.text


def test_simultaneous_messages_of_one_user_all_get_a_reply(base, tmp_path):  # noqa: F811
    base.release([("A", approve(base))], "หัวหน้า")
    gateway = conversation(base, SqliteSessions(Database(tmp_path / "s.db"), CLOCK))
    with ThreadPoolExecutor(max_workers=8) as pool:
        replies = list(pool.map(lambda _: gateway.chat("u", QUESTION), range(80)))
    assert {r["kind"] for r in replies} == {"answer"}


def test_changing_the_model_mid_dialogue_loses_nothing(base):  # noqa: F811
    base.release([("A", approve(base, conditions=(MEMBER,)))], "หัวหน้า")
    sessions = InMemorySessions()
    first = conversation(base, sessions, Recorder())
    first.chat("u", QUESTION)
    first.chat("u", "เป็น")
    assert answers(conversation(base, sessions).chat("u", QUESTION)) == ["คำตอบสมมติ"]
