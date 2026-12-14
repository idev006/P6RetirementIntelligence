"""In doubt and without an AI helper, up to five questions are offered, down to a lower floor (Owner 2026-12-14).

What is answered outright does not change. Content is made up.
"""

import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.memory import InMemoryFaqRepository, InMemorySessions, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.config import DEFAULTS, SCHEMA
from p6ri.domain.faq import Condition, Evidence, SearchEntry
from p6ri.domain.messages import Candidate, Command, Kind
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.orchestration.ask import AskPipeline
from p6ri.presentation.line import MAX_BUTTONS, MAX_LABEL, messages
from test_confirm_first import Answers, Found
from test_knowledge_db import CLOCK, base  # noqa: F401

BEFORE = {"retrieval.offers": 3, "retrieval.offer_score": 0.30}  # the two values that undo the change
MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่")
QUESTIONS = {"T1": "เบิกค่าเดินทางตัวอย่างได้อย่างไร", "T2": "เบิกค่าที่พักตัวอย่างได้เท่าไร",
             "T3": "เบิกค่าอาหารตัวอย่างต้องใช้อะไร", "T4": "เบิกค่าโทรศัพท์ตัวอย่างได้ไหม",
             "T5": "เบิกค่าน้ำมันตัวอย่างยื่นที่ใด", "T6": "เบิกค่าอบรมตัวอย่างภายในกี่วัน",
             "T7": "ยืมอุปกรณ์ตัวอย่างคืนเมื่อใด"}
LOW = "เบิกค่าตัวอย่าง"  # in the bot's subject; the closest question scores 0.27, five score 0.20 or more
LOW_FIVE = ["T1", "T2", "T4", "T5", "T6"]
OUTSIDE = "ร้านอาหารตัวอย่างอร่อยไหม"  # not the bot's subject, yet the closest question scores 0.28
FAMILY = "ลูกเบิกค่าตัวอย่างแทนได้ไหม"  # about a family member, no topic named; T4 scores 0.30


def scores(*values):
    return Found(*[Candidate(name, f"คำถาม {name}", value) for name, value in zip("ABCDEFG", values)])


def ask(found, config=None, **payload):
    reply = AskPipeline(found, Answers()).handle(Command("ask", {"q": "อยากทราบเรื่องหนึ่ง", **payload}, config=config or {}))
    return reply.code, [c.faq_id for c in reply.candidates]


def gateway(config=None):
    faqs = [synthetic_faq(i, conditions=(MEMBER,) if i == "T6" else ()) for i in QUESTIONS]
    built = build_gateway(InMemoryFaqRepository(faqs, [SearchEntry(i, q, ()) for i, q in QUESTIONS.items()]),
                          sessions=InMemorySessions())
    if config:
        assert built.execute("config.set", config, role=SYSTEM_ADMIN)["code"] != "invalid_config"
    return built


def shown(reply):
    return [c["faq_id"] for c in reply["candidates"]]


# ----- the decision (ask) -----

def test_a_weak_match_is_offered_with_the_next_closest_up_to_five():
    found = scores(0.50, 0.35, 0.28, 0.25, 0.22, 0.21, 0.15)
    assert ask(found) == ("unsure", ["A", "B", "C", "D", "E"])
    assert ask(found, BEFORE) == ("unsure", ["A", "B"])


def test_close_matches_are_offered_with_the_next_closest_up_to_five():
    found = scores(0.50, 0.48, 0.40, 0.25, 0.21, 0.20, 0.10)
    assert ask(found) == ("ambiguous", ["A", "B", "C", "D", "E"])
    assert ask(found, BEFORE) == ("ambiguous", ["A", "B"])


def test_nothing_under_the_floor_is_offered():
    assert ask(scores(0.50, 0.21, 0.19, 0.10)) == ("unsure", ["A", "B"])
    assert ask(scores(0.19, 0.15), in_domain="1")[0] == "no_match"


def test_below_the_answering_floor_questions_are_offered_only_inside_the_subject():
    found = scores(0.28, 0.22, 0.10)
    assert ask(found, in_domain="1") == ("unsure", ["A", "B"])
    assert ask(found)[0] == "no_match"
    assert ask(found, BEFORE, in_domain="1")[0] == "no_match"


def test_the_values_of_before_offer_three_and_fill_nothing():
    assert ask(scores(0.50, 0.40, 0.35, 0.32, 0.25), BEFORE) == ("unsure", ["A", "B", "C"])
    assert ask(scores(0.50, 0.48, 0.47, 0.46, 0.30), BEFORE) == ("ambiguous", ["A", "B", "C"])


@pytest.mark.parametrize("config", [None, BEFORE])
def test_a_sure_match_is_still_answered_outright(config):
    assert ask(scores(0.70, 0.30, 0.25, 0.22), config)[0] == "answered"
    assert ask(scores(0.60, 0.50, 0.25), config)[0] == "answered"


def test_an_ai_helper_out_of_reach_changes_nothing_here():
    class Silent:
        def choose(self, question, candidates):
            return None

    reply = AskPipeline(scores(0.50, 0.35, 0.28, 0.25), Answers(), chooser=Silent()).handle(
        Command("ask", {"q": "อยากทราบเรื่องหนึ่ง", "in_domain": "1"}, config={}))
    assert [c.faq_id for c in reply.candidates] == ["A", "B"]


# ----- the settings -----

def test_the_two_settings_have_bounds():
    assert (DEFAULTS["retrieval.offers"], DEFAULTS["retrieval.offer_score"]) == (5, 0.20)
    for key, value in BEFORE.items():
        assert SCHEMA[key].parse(str(value)) == value
    for key, value in (("retrieval.offers", "6"), ("retrieval.offers", "0"), ("retrieval.offer_score", "0.1")):
        with pytest.raises(ValueError):  # 0.10 was tried and refused: it offers buttons to trap questions
            SCHEMA[key].parse(value)


# ----- the conversation -----

def test_search_always_looks_at_fifteen():
    assert len(gateway().execute("retrieval.search", {"q": LOW})["candidates"]) == len(QUESTIONS)


def test_a_question_inside_the_subject_gets_buttons_instead_of_no_answer():
    reply = gateway().chat("u", LOW)
    assert (reply["kind"], reply["code"], shown(reply)) == ("clarify", "unsure", LOW_FIVE)
    assert [c["label"] for c in reply["choices"]] == [f"ข้อ {i}" for i in range(1, 6)]
    assert all(f"{i}) {QUESTIONS[f]}" in reply["text"] for i, f in enumerate(LOW_FIVE, 1))
    assert not reply["answers"]


def test_a_question_outside_the_subject_is_still_refused():
    reply = gateway().chat("u", OUTSIDE)
    assert reply["code"] == "out_of_scope" and not reply["candidates"] and not reply["answers"]


def test_a_family_question_shows_what_search_found_before_the_topic_menu():
    reply = gateway().chat("u", FAMILY)
    assert (reply["code"], shown(reply)) == ("unsure", ["T4"]) and not reply["answers"]
    assert [c["value"] for c in reply["choices"]] == ["ใช่", "ไม่ใช่"]


def test_the_values_of_before_bring_the_old_replies_back():
    old = gateway(BEFORE)
    assert old.chat("a", LOW)["code"] == "no_match"
    assert old.chat("b", FAMILY)["code"] == "which_topic"
    assert old.chat("c", OUTSIDE)["code"] == "out_of_scope"


@pytest.mark.parametrize("config", [None, BEFORE])
def test_its_own_question_is_still_answered_outright(config):
    reply = gateway(config).chat("u", QUESTIONS["T1"])
    assert [a["faq_id"] for a in reply["answers"]] == ["T1"]


@pytest.mark.parametrize("typed", ["5", "ข้อ 5"])
def test_the_fifth_of_five_is_picked_by_number_and_its_membership_question_takes_not_sure(typed):
    target = gateway()
    target.chat("u", LOW)
    asked = target.chat("u", typed)
    assert asked["code"] == "missing:gpf_member" and not asked["answers"]
    assert "ไม่แน่ใจ" in [c["value"] for c in asked["choices"]]
    hint = target.chat("u", "ไม่แน่ใจ")
    assert hint["code"] == "missing:gpf_member" and not hint["answers"]
    assert [a["faq_id"] for a in target.chat("u", "เป็น")["answers"]] == ["T6"]


def test_a_number_past_the_list_picks_nothing():
    target = gateway()
    target.chat("u", LOW)
    assert not target.chat("u", "6")["answers"]


def test_five_buttons_fit_line():
    built = messages(gateway().chat("u", LOW))
    items = built[-1]["quickReply"]["items"]
    assert 5 <= len(items) <= MAX_BUTTONS and all(len(i["action"]["label"]) <= MAX_LABEL for i in items)
    assert [i["action"]["text"] for i in items[:5]] == ["1", "2", "3", "4", "5"]


def test_a_held_question_is_never_offered(base):  # noqa: F811
    for faq_id, question in QUESTIONS.items():
        base.register(SearchEntry(faq_id, question, ()), "หมวด", 1)
        base.add_version(synthetic_faq(faq_id, evidence=(Evidence("doc", "หน้า 1", "q", False),)), question)
    base.hold("T2", "suspended", "ผู้ดูแล")
    target = build_gateway(KnowledgeRepository(base, preview=True), CLOCK, preview=True, sessions=InMemorySessions())
    reply = target.chat("u", LOW)
    assert reply["code"] == "unsure" and len(shown(reply)) >= 4 and "T2" not in shown(reply)
    assert QUESTIONS["T2"] not in reply["text"]
    for number in "12345":  # whatever is tapped, the held one is not what comes back
        target.chat(f"u{number}", LOW)
        after = target.chat(f"u{number}", number)
        assert "T2" not in [a["faq_id"] for a in after["answers"]]
