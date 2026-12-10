"""The AI choosing a FAQ is not enough to answer with it: a weak match is confirmed with the user first."""

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.memory import InMemorySessions
from p6ri.composition import build_gateway
from p6ri.domain.faq import Condition
from p6ri.domain.messages import Candidate, Command, Kind, Reply
from p6ri.orchestration.ask import AskPipeline
from test_knowledge_db import CLOCK, approve, base  # noqa: F401

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่")


class Found:
    def __init__(self, *candidates):
        self.candidates = candidates

    def handle(self, command):
        return Reply(Kind.ANSWER, "", "found", candidates=self.candidates)


class Answers:
    def handle(self, command):
        return Reply(Kind.ANSWER, "คำตอบ " + command.payload["faq_ids"], "answered")


class Picks:
    def __init__(self, faq_id):
        self.faq_id = faq_id

    def choose(self, question, candidates):
        return self.faq_id


def ask(score, config=None):
    found = Found(Candidate("A", "คำถามเอ", score), Candidate("B", "คำถามบี", 0.25))
    pipeline = AskPipeline(found, Answers(), chooser=Picks("A"))
    return pipeline.handle(Command("ask", {"q": "อยากทราบเรื่องหนึ่ง"}, config=config or {}))


def test_a_weak_match_is_confirmed_before_answering():
    reply = ask(0.3)
    assert (reply.kind, reply.code) == (Kind.CLARIFY, "unsure")
    assert [c.faq_id for c in reply.candidates] == ["A", "B"]  # the AI's pick first, then the next closest


def test_a_close_match_is_answered_at_once():
    assert ask(0.8).code == "answered"


def test_the_threshold_is_a_setting():
    assert ask(0.3, {"retrieval.ai_sure_score": 0.0}).code == "answered"


class NeedsMembership:
    def handle(self, command):
        if "fact.gpf_member" not in command.payload:
            return Reply(Kind.CLARIFY, "ท่านเป็นสมาชิก กบข. หรือไม่", "missing:gpf_member")
        return Reply(Kind.ANSWER, "คำตอบ", "answered")


def test_when_a_fact_is_needed_one_question_confirms_and_asks_for_it():
    found = Found(Candidate("A", "คำถามเอ", 0.3), Candidate("B", "คำถามบี", 0.25))
    reply = AskPipeline(found, NeedsMembership(), chooser=Picks("A")).handle(
        Command("ask", {"q": "อยากทราบเรื่องหนึ่ง"}, config={}))
    assert reply.code == "missing:gpf_member" and "คำถามเอ" in reply.text and not reply.answers
    assert [c.faq_id for c in reply.candidates] == ["A", "B"]


def test_saying_it_is_not_that_subject_leaves_the_question(base):  # noqa: F811
    """The question that names a FAQ has a way out, and the way out answers nothing."""
    base.release([("A", approve(base, conditions=(MEMBER,)))], "หัวหน้า")

    class PicksA:
        def choose(self, question, candidates):
            return "A"

    gateway = build_gateway(KnowledgeRepository(base), CLOCK, sessions=InMemorySessions(), chooser=PicksA())
    asked = gateway.chat("u", "ขอจองสถานที่หน่อยได้ไหม จอง")
    assert asked["code"] == "missing:gpf_member" and asked["answers"] == []
    assert "ไม่ใช่เรื่องนี้" in [c["value"] for c in asked["choices"]]
    assert gateway.chat("u", "ไม่ใช่เรื่องนี้")["answers"] == []
    assert gateway.chat("u", "เป็น")["answers"] == []


def test_up_to_five_questions_are_offered_the_pick_first():
    found = Found(Candidate("A", "เอ", 0.3), *[Candidate(i, i, 0.2) for i in "BCDEF"], Candidate("G", "จี", 0.05))
    reply = AskPipeline(found, Answers(), chooser=Picks("C")).handle(Command("ask", {"q": "อยากทราบเรื่องหนึ่ง"}, config={}))
    assert [c.faq_id for c in reply.candidates] == ["C", "A", "B", "D", "E"]


def test_the_membership_question_lets_another_one_be_picked_by_number():
    found = Found(Candidate("A", "คำถามเอ", 0.3), Candidate("B", "คำถามบี", 0.25))
    reply = AskPipeline(found, NeedsMembership(), chooser=Picks("A")).handle(
        Command("ask", {"q": "อยากทราบเรื่องหนึ่ง"}, config={}))
    assert "1) คำถามบี" in reply.text
