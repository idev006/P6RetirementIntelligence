"""The AI choosing a FAQ is not enough to answer with it: a weak match is confirmed with the user first."""

from p6ri.domain.messages import Candidate, Command, Kind, Reply
from p6ri.orchestration.ask import AskPipeline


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
