"""A refusal caused by an earlier answer must say so and be correctable."""

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.memory import InMemorySessions
from p6ri.composition import build_gateway
from p6ri.domain.faq import Condition
from p6ri.presentation import view
from test_knowledge_db import CLOCK, QUESTION, approve, base  # noqa: F401

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")


def system(base):  # noqa: F811
    base.release([("A", approve(base, conditions=(MEMBER,)))], "หัวหน้า")
    return build_gateway(KnowledgeRepository(base), CLOCK, sessions=InMemorySessions())


def test_reason_is_shown_and_one_tap_corrects_it(base):  # noqa: F811
    gateway = system(base)
    gateway.chat("u", QUESTION)
    gateway.chat("u", "ไม่เป็น")
    refused = gateway.chat("u", QUESTION)  # remembered: the user meets this again later
    assert refused["code"] == "not_applicable"
    assert any("แจ้งไว้ว่าไม่เป็นสมาชิก" in c.text for c in view.components(refused)[:-1])
    assert [c["value"] for c in refused["choices"]] == ["เป็น", "เริ่มใหม่"]
    assert gateway.chat("u", "เป็นครับ")["answers"][0]["faq_id"] == "A"


def test_another_question_drops_the_offer(base):  # noqa: F811
    gateway = system(base)
    gateway.chat("u", QUESTION)
    gateway.chat("u", "ไม่เป็น")
    gateway.chat("u", "สวัสดี")
    assert gateway.chat("u", "เป็น")["answers"] == []
