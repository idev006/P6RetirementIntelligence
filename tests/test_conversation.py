"""Multi-turn behaviour with synthetic data (UC02, UC08, UC09, UC10 and isolation)."""

from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock, InMemoryFaqRepository, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import Condition, SearchEntry

MEMBER = Condition("gpf_member", ("yes",), "เป็นสมาชิกไหม")


@pytest.fixture
def chat():
    repository = InMemoryFaqRepository(
        [synthetic_faq("SMALL"), synthetic_faq("BIG", answer="ใหญ่"),
         synthetic_faq("LOAN", answer="กู้", conditions=(MEMBER,))],
        [SearchEntry("SMALL", "จองห้องประชุมเล็ก"), SearchEntry("BIG", "จองห้องประชุมใหญ่"),
         SearchEntry("LOAN", "ยืมเงินกองกลางตัวอย่าง")])
    gateway = build_gateway(repository, FixedClock(date(2026, 12, 8)))

    def send(text, user="u1"):
        return gateway.execute("chat", {"user": user, "q": text})

    return send


def answered(result):
    return [a["faq_id"] for a in result["answers"]]


@pytest.mark.parametrize(("pick", "faq_id"), [("1", None), ("๒ครับ", None)])
def test_user_can_pick_an_offered_option(chat, pick, faq_id):
    offered = chat("จองห้องประชุม")
    assert offered["code"] == "ambiguous"
    index = 0 if pick.startswith("1") else 1
    assert answered(chat(pick)) == [offered["candidates"][index]["faq_id"]]


def test_pick_is_consumed_once(chat):
    chat("จองห้องประชุม")
    chat("1")
    assert answered(chat("1")) == []


def test_fact_is_asked_once_then_remembered(chat):
    assert chat("ยืมเงินกองกลางตัวอย่าง")["code"] == "missing:gpf_member"
    assert answered(chat("เป็นครับ")) == ["LOAN"]
    assert answered(chat("ยืมเงินกองกลางตัวอย่าง")) == ["LOAN"]


def test_not_a_member_is_told_to_contact_staff(chat):
    chat("ยืมเงินกองกลางตัวอย่าง")
    result = chat("ไม่เป็นค่ะ")
    assert (result["code"], answered(result)) == ("not_applicable", [])
    assert "เจ้าหน้าที่" in result["text"]


def test_correction_replaces_the_fact(chat):
    chat("ยืมเงินกองกลางตัวอย่าง")
    chat("เป็น")
    assert chat("จำผิด ไม่ได้เป็นสมาชิก กบข.")["code"] == "fact_updated"
    assert chat("ยืมเงินกองกลางตัวอย่าง")["code"] == "not_applicable"


def test_hypothetical_statement_is_not_stored(chat):
    chat("สมมติว่าเป็นสมาชิก")
    assert chat("ยืมเงินกองกลางตัวอย่าง")["code"] == "missing:gpf_member"


def test_reset_forgets_facts_and_pending_question(chat):
    chat("ยืมเงินกองกลางตัวอย่าง")
    chat("เป็น")
    assert chat("เริ่มเรื่องใหม่ ลืมข้อมูลก่อนหน้า")["code"] == "reset"
    assert chat("ยืมเงินกองกลางตัวอย่าง")["code"] == "missing:gpf_member"


def test_new_question_drops_the_pending_one(chat):
    chat("ยืมเงินกองกลางตัวอย่าง")
    assert answered(chat("จองห้องประชุมเล็ก")) == ["SMALL"]
    assert answered(chat("เป็น")) == []


def test_users_do_not_share_state(chat):
    chat("ยืมเงินกองกลางตัวอย่าง", "u1")
    chat("เป็น", "u1")
    assert chat("ยืมเงินกองกลางตัวอย่าง", "u2")["code"] == "missing:gpf_member"
    chat("จองห้องประชุม", "u1")
    assert answered(chat("1", "u2")) == []


def test_bare_term_asks_what_is_meant():
    repository = InMemoryFaqRepository(
        [synthetic_faq("DEF")], [SearchEntry("DEF", "บำนาญคืออะไร")])
    gateway = build_gateway(repository, FixedClock(date(2026, 12, 8)))
    result = gateway.execute("chat", {"user": "u", "q": "บำนาญครับ"})
    assert (result["kind"], result["code"], answered(result)) == ("clarify", "confirm", [])
    assert answered(gateway.execute("chat", {"user": "u", "q": "ใช่"})) == ["DEF"]
