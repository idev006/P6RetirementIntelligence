"""When AI cannot tell, unrelated questions are not offered. Content is made up."""

from p6ri.composition import build_gateway
from p6ri.domain.messages import UNCLEAR


class Unsure:
    def choose(self, question, candidates):
        return UNCLEAR


def ask(text):
    return build_gateway(chooser=Unsure()).chat("u", text)


def test_far_questions_are_not_offered_as_choices():
    reply = ask("สอบถามเรื่องการเบิกค่าอาหารของหน่วยงานครับ")
    assert reply["code"] == "no_match" and reply["candidates"] == []


def test_close_questions_are_still_offered():
    reply = ask("จองห้องประชุมตัวอย่างได้ที่ไหนบ้าง")
    assert reply["code"] == "ambiguous" and reply["candidates"][0]["faq_id"] == "DEMO-001"
