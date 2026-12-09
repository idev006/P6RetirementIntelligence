"""With nobody to confirm a weak match, the user is asked. Content is made up."""

import pytest

from p6ri.composition import build_gateway
from p6ri.domain.dialogue import PERSONAL_AMOUNT
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.domain.thai_text import normalize


class Silent:
    """An external helper that is out of reach."""

    def choose(self, question, candidates):
        return None


@pytest.mark.parametrize("chooser", [None, Silent()])
def test_a_weak_match_is_offered_unless_its_topic_was_named(chooser):
    gateway = build_gateway(chooser=chooser)
    strict = {"retrieval.sure_score": "1.0"}
    gateway.execute("config.set", strict, role=SYSTEM_ADMIN)
    reply = gateway.execute("ask", {"q": "จองห้องประชุมยังไง"})
    assert reply["code"] == "unsure" and not reply["answers"]
    top = reply["candidates"][0]["faq_id"]
    assert gateway.execute("ask", {"q": "จองห้องประชุมยังไง", "on_topic": top})["answers"]


@pytest.mark.parametrize(("question", "money"), [
    ("ผมจะเกษียณวันที่เท่าไหร่ รู้ได้ยังไง", False), ("ผมเบิกให้ลูกได้ถึงอายุเท่าไร", False),
    ("ผมเกษียณปีเท่าไร", False), ("ผมจะได้บำนาญเท่าไร", True), ("เงินเดือนเท่านี้ ผมได้กี่บาท", True),
    ("ช่วยคำนวณเงินให้หน่อย", True)])
def test_a_date_or_age_is_not_taken_for_a_personal_amount(question, money):
    assert bool(PERSONAL_AMOUNT.search(normalize(question))) is money
