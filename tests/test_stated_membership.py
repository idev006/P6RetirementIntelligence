"""A question that says "I am a fund member" is answered as a member's, never with the non-member rules."""

import pytest

from p6ri.domain.dialogue import stated_membership
from p6ri.domain.messages import Candidate, Command, Kind, Reply
from p6ri.domain.thai_text import normalize
from p6ri.orchestration.ask import AskPipeline


@pytest.mark.parametrize("said,expected", [
    ("เงินเดือน 45,000 อายุราชการ 32 ปี เป็น กบข. บำนาญเดือนละเท่าไหร่", "yes"),
    ("ผมเป็นสมาชิก กบข. จะได้บำเหน็จดำรงชีพไหม", "yes"),
    ("ผมไม่ได้เป็น กบข. บำนาญคิดยังไง", "no"),
    ("ไม่เป็นสมาชิกกบข ได้บำนาญเท่าไร", "no"),
    ("ผมไม่ได้เข้า กบข. บำนาญจะได้เดือนละเท่าไหร่", "no"),
    ("ผมเป็น กบข. หรือเปล่า", ""),
    ("ต้องเป็นสมาชิก กบข. ไหมถึงจะได้บำนาญ", ""),
    ("ผู้ไม่เป็นสมาชิก กบข. ได้บำเหน็จตกทอดกี่เท่า", ""),
    ("คนที่เป็น กบข. ได้อะไรบ้าง", ""),
    ("ถ้าเป็น กบข. จะได้เท่าไร", ""),
    ("กบข. คืออะไร", ""),
])
def test_what_counts_as_saying_it(said, expected):
    assert stated_membership(normalize(said)) == expected


class Found:
    def __init__(self, candidates):
        self.candidates = candidates

    def handle(self, command):
        return Reply(Kind.INFO, "", "found", candidates=tuple(self.candidates))


class Everything:
    def __init__(self):
        self.shown = []

    def choose(self, question, candidates):
        self.shown = [c.faq_id for c in candidates]
        return tuple(self.shown)


CATALOG = [Candidate("OLD", "วิธีคำนวณบำนาญสำหรับผู้ไม่เป็นสมาชิก กบข. ทำอย่างไร", 0.3),
           Candidate("GPF", "วิธีคำนวณบำนาญของสมาชิก กบข. ทำอย่างไร", 0.2)]


@pytest.mark.parametrize("facts,question,shown", [
    ({"fact.gpf_member": "yes"}, "บำนาญเดือนละเท่าไร", ["GPF"]),
    ({}, "บำนาญเดือนละเท่าไร", ["OLD", "GPF"]),
    ({"fact.gpf_member": "yes"}, "เพื่อนไม่เป็นสมาชิก กบข. คิดบำนาญยังไง", ["OLD", "GPF"]),
])
def test_a_member_is_not_offered_the_non_member_rules(facts, question, shown):
    chooser = Everything()
    AskPipeline(Found(CATALOG), None, chooser=chooser).handle(Command("ask", {"q": question, **facts}))
    assert chooser.shown == shown
