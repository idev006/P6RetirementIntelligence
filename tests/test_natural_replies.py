"""A natural reply to the bot's own prompt is understood: typed numbers, "not sure", no repeats. Content is made up."""

from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock, InMemoryFaqRepository, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import PREVIEW_STATUS, Condition, Evidence, SearchEntry
from p6ri.orchestration.conversation import TEXT
from p6ri.presentation.view import UNVERIFIED, blocks, choices

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
QUESTIONS = {"MAIN": "ยืมอุปกรณ์สมมติได้ไหม", "NEXT1": "ยืมอุปกรณ์สมมติได้กี่วัน", "NEXT2": "ค่าปรับอุปกรณ์สมมติคิดอย่างไร",
             "LOAN": "ยืมเงินกองกลางตัวอย่าง", "SMALL": "จองห้องประชุมเล็ก", "BIG": "จองห้องประชุมใหญ่"}


class Linked(InMemoryFaqRepository):
    def related(self, faq_id: str) -> list[str]:
        return ["NEXT1", "NEXT2"] if faq_id == "MAIN" else []


@pytest.fixture
def chat():
    faqs = [synthetic_faq(f, answer=f"คำตอบ {f}", conditions=(MEMBER,) if f == "LOAN" else ()) for f in QUESTIONS]
    gateway = build_gateway(Linked(faqs, [SearchEntry(f, q) for f, q in QUESTIONS.items()]),
                            FixedClock(date(2026, 12, 8)))
    return lambda text, user="u1": gateway.chat(user, text)


def answered(result):
    return [a["faq_id"] for a in result["answers"]]


# ----- a typed number picks from the list on screen -----

@pytest.mark.parametrize(("typed", "faq_id"), [
    ("1", "NEXT1"), ("ข้อ 2", "NEXT2"), ("ข้อ2", "NEXT2"), ("ถามต่อข้อ 1", "NEXT1"), ("ถามต่อข้อ1ครับ", "NEXT1"),
    ("๒", "NEXT2"), ("ข้อที่ 1", "NEXT1")])
def test_a_typed_number_picks_a_related_question_like_its_button(chat, typed, faq_id):
    first = chat(QUESTIONS["MAIN"])
    assert [label for label, _ in choices(first)] == ["ถามต่อข้อ 1", "ถามต่อข้อ 2"]
    tapped = chat(choices(first)[int(faq_id[-1]) - 1][1], "u2") if chat(QUESTIONS["MAIN"], "u2") else None
    typed_reply = chat(typed)
    assert answered(typed_reply) == [faq_id]
    assert (typed_reply["code"], blocks(typed_reply)) == (tapped["code"], blocks(tapped))


@pytest.mark.parametrize("typed", ["3", "0", "ข้อ 9", "ถามต่อข้อ 3"])
def test_a_number_outside_the_related_list_is_as_before(chat, typed):
    chat(QUESTIONS["MAIN"])
    assert chat(typed)["code"] == chat(typed, "nobody")["code"] == "out_of_scope"


@pytest.mark.parametrize("typed", ["1", "ข้อ 2", "ถามต่อข้อ 1"])
def test_a_number_without_a_list_is_as_before(chat, typed):
    assert chat(typed)["code"] == "out_of_scope"
    chat(QUESTIONS["MAIN"])
    chat("สวัสดี")  # the list is no longer what the bot last showed
    assert chat(typed)["code"] == "out_of_scope"
    chat(QUESTIONS["NEXT1"])  # an answer with no list under it
    assert chat(typed)["code"] == "out_of_scope"


def test_a_related_pick_is_consumed_and_the_new_answer_sets_the_list(chat):
    chat(QUESTIONS["MAIN"])
    assert answered(chat("1")) == ["NEXT1"]
    assert chat("1")["code"] == "out_of_scope"  # NEXT1 lists nothing


@pytest.mark.parametrize(("typed", "index"), [("ข้อ 1", 0), ("ข้อ 2", 1), ("ข้อ2ค่ะ", 1), ("2", 1)])
def test_item_n_picks_from_a_which_one_list(chat, typed, index):
    offered = chat("จองห้องประชุม")
    assert offered["code"] == "ambiguous" and [label for label, _ in choices(offered)] == ["ข้อ 1", "ข้อ 2"]
    assert answered(chat(typed)) == [offered["candidates"][index]["faq_id"]]


def test_item_n_out_of_range_in_a_which_one_list_is_as_before(chat):
    chat("จองห้องประชุม")
    chat("จองห้องประชุม", "u2")
    assert chat("ข้อ 3")["code"] == chat("3", "u2")["code"]


# ----- "not sure" to the membership question -----

@pytest.mark.parametrize("typed", ["ไม่แน่ใจ", "ไม่แน่ใจครับ", "ไม่รู้", "ไม่ทราบค่ะ", "ไม่รู้ว่าเป็นหรือเปล่า",
                                   "ผมไม่แน่ใจว่าเป็นสมาชิกไหม", "จำไม่ได้"])
def test_not_sure_about_membership_gets_the_hint_and_the_question_again(chat, typed):
    asked = chat(QUESTIONS["LOAN"])
    assert asked["code"] == "missing:gpf_member"
    assert [label for label, _ in choices(asked)] == ["เป็น", "ไม่เป็น", "ไม่แน่ใจ"]
    reply = chat(typed)
    assert reply["code"] == "missing:gpf_member" and not reply["answers"]
    assert reply["text"] == f"{TEXT['unsure_member']}\n{MEMBER.question}"
    assert [label for label, _ in choices(reply)] == ["เป็น", "ไม่เป็น", "ไม่แน่ใจ"]
    assert answered(chat("เป็น")) == ["LOAN"]  # still pending; nothing was guessed


def test_not_sure_stores_no_membership(chat):
    chat(QUESTIONS["LOAN"])
    chat("ไม่แน่ใจ")
    chat(QUESTIONS["SMALL"])
    assert chat(QUESTIONS["LOAN"])["code"] == "missing:gpf_member"


def test_the_hint_is_what_the_web_page_says():
    assert TEXT["unsure_member"] == "ดูได้จากแอป กบข. (ถ้าเข้าใช้ได้แปลว่าเป็นสมาชิก) หรือถามฝ่ายการเงินต้นสังกัด"


@pytest.mark.parametrize("typed", ["ไม่แน่ใจ", "ไม่รู้"])
def test_not_sure_with_nothing_asked_is_as_before(chat, typed):
    assert chat(typed)["code"] == "out_of_scope"
    chat(QUESTIONS["SMALL"])
    reply = chat(typed)
    assert reply["code"] in ("out_of_scope", "no_match") and TEXT["unsure_member"] not in reply["text"]


# ----- nothing is shown twice -----

LONG = "ผู้ยืมต้องยื่นใบยืมก่อน\nยืมได้ครั้งละไม่เกิน 7 วัน"


def keyed(key, quote="ข้อความอ้างอิงสมมติ", status=PREVIEW_STATUS):
    evidence = (Evidence("ระเบียบสมมติ", "ข้อ 5", quote, True, "https://example.test/r.pdf"),)
    faq = synthetic_faq("K", answer=LONG, key=key, status=status, evidence=evidence)
    gateway = build_gateway(InMemoryFaqRepository([faq], [SearchEntry("K", "ยืมของได้กี่วัน")]), preview=True)
    return gateway.chat("u", "ยืมของได้กี่วัน")


def test_no_full_text_button_when_the_full_text_was_just_shown():
    reply = keyed(LONG)
    assert LONG in blocks(reply) and "ดูตัวบทเต็ม" not in [label for label, _ in choices(reply)]
    assert not any("ดูตัวบทเต็ม" in b for b in blocks(reply))


def test_the_full_text_button_stays_when_only_a_part_was_shown():
    reply = keyed("ยืมได้ครั้งละไม่เกิน 7 วัน")
    assert choices(reply)[0] == ("ดูตัวบทเต็ม", "ดูตัวบทเต็ม")


def test_a_quote_the_answer_already_shows_is_not_repeated_under_it():
    reply = keyed("", quote="ผู้ยืมต้องยื่นใบยืมก่อน")
    assert blocks(reply) == [UNVERIFIED, LONG, "อ้างอิง 1: ระเบียบสมมติ | ข้อ 5"]
    assert reply["answers"][0]["references"] == ["ระเบียบสมมติ | ข้อ 5 | ผู้ยืมต้องยื่นใบยืมก่อน"]  # the data is whole
    assert reply["answers"][0]["links"] == ["https://example.test/r.pdf"]


def test_a_quote_that_is_not_on_screen_stays():
    assert blocks(keyed(""))[-1] == "อ้างอิง 1: ระเบียบสมมติ | ข้อ 5 | ข้อความอ้างอิงสมมติ"
    part = keyed("ยืมได้ครั้งละไม่เกิน 7 วัน", quote="ผู้ยืมต้องยื่นใบยืมก่อน")  # in the full text, not in the part shown
    assert "อ้างอิง 1: ระเบียบสมมติ | ข้อ 5 | ผู้ยืมต้องยื่นใบยืมก่อน" in blocks(part)


def test_asking_for_the_quote_still_gives_it():
    faq = synthetic_faq("K", answer=LONG, evidence=(Evidence("ระเบียบสมมติ", "ข้อ 5", "ผู้ยืมต้องยื่นใบยืมก่อน", True),))
    gateway = build_gateway(InMemoryFaqRepository([faq], [SearchEntry("K", "ยืมของได้กี่วัน")]))
    gateway.chat("u", "ยืมของได้กี่วัน")
    assert "อ้างอิง 1: ระเบียบสมมติ | ข้อ 5 | ผู้ยืมต้องยื่นใบยืมก่อน" in blocks(gateway.chat("u", "ขอดูอ้างอิง"))
