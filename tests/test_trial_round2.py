"""Second batch from the usability trial: the bot leaves no dead end where it has something to offer.

"How much will I get" leads to the method written for the person's own group, asking for a person gives the
contact details, the greeting says what the bot covers, and a short follow-up about a relative stays on the
subject. Content is made up; no stored answer, rule or search threshold is touched.
"""

from datetime import date

import pytest

import p6ri.composition as composition
from p6ri.adapters.memory import FixedClock, InMemoryFaqRepository, synthetic_faq
from p6ri.composition import PROJECT_ROOT, build_gateway
from p6ri.domain.config import DEFAULTS
from p6ri.domain.dialogue import read
from p6ri.domain.faq import PREVIEW_STATUS, Condition, SearchEntry, Topic
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.orchestration.conversation import TEXT
from p6ri.presentation import contact_page
from p6ri.presentation.line import MAX_BUTTONS, MAX_LABEL
from p6ri.presentation.view import blocks, choices

CLOCK = FixedClock(date(2026, 12, 8))
MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
NOT_MEMBER = Condition("gpf_member", ("no",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
TOPICS = [Topic("pension", "บำนาญ", ("บำนาญ",)), Topic("gpf", "กองทุน กบข.", ("กบข", "กองทุน"))]
ASKED = "ผมจะได้บำนาญเท่าไร"
PLACEHOLDER = DEFAULTS["communication.contact"]


def answered(result):
    return [a["faq_id"] for a in result["answers"]]


def labels(result):
    return [label for label, _ in choices(result)]


# ----- B1: "how much pension will I get" -----

def method_chat(monkeypatch, status="published", pairs=(("M", "N"),)):
    """M: the method for members (found by topic and aspect). N: the same question for non-members (untagged)."""
    monkeypatch.setattr(composition, "member_versions", lambda root: [list(p) for p in pairs])
    faqs = [synthetic_faq("M", answer="วิธีสมมติของสมาชิก", conditions=(MEMBER,), status=status),
            synthetic_faq("N", answer="วิธีสมมติของผู้ไม่เป็นสมาชิก", conditions=(NOT_MEMBER,), status=status),
            synthetic_faq("S", answer="เงินสะสมสมมติ", status=status)]
    entries = [SearchEntry("M", "สมาชิกตัวอย่างคำนวณบำนาญอย่างไร", (), "pension", "amount"),
               SearchEntry("N", "วิธีคำนวณบำนาญตัวอย่างของผู้ไม่เป็นสมาชิก"),
               SearchEntry("S", "ส่งเงินสะสมตัวอย่างได้เท่าไร", (), "gpf", "amount")]
    gateway = build_gateway(InMemoryFaqRepository(faqs, entries, TOPICS), CLOCK, preview=status != "published")
    return lambda text, user="u1": gateway.chat(user, text)


def test_membership_not_known_the_one_question_is_asked_and_each_group_gets_its_own_method(monkeypatch):
    chat = method_chat(monkeypatch)
    for said, faq_id in (("ไม่เป็น", "N"), ("เป็น", "M"), ("ไม่เป็นครับ", "N")):
        asked = chat(ASKED, said)
        assert asked["code"] == "calculator_not_approved" and asked["answers"] == []
        assert asked["text"].endswith(f"{TEXT['method_first']}\n{MEMBER.question}")
        assert labels(asked) == ["เป็น", "ไม่เป็น", "ไม่แน่ใจ"]
        assert answered(chat(said, said)) == [faq_id]


def test_not_sure_gets_the_hint_and_the_question_stays(monkeypatch):
    chat = method_chat(monkeypatch)
    chat(ASKED)
    unsure = chat("ไม่แน่ใจ")
    assert unsure["text"].startswith(TEXT["unsure_member"]) and labels(unsure) == ["เป็น", "ไม่เป็น", "ไม่แน่ใจ"]
    assert answered(chat("ไม่เป็น")) == ["N"]


@pytest.mark.parametrize(("stated", "faq_id", "question"), [
    ("ผมไม่เป็นสมาชิก กบข.", "N", "วิธีคำนวณบำนาญตัวอย่างของผู้ไม่เป็นสมาชิก"),
    ("ผมเป็นสมาชิก กบข.", "M", "สมาชิกตัวอย่างคำนวณบำนาญอย่างไร")])
def test_membership_already_known_the_fitting_method_is_offered(monkeypatch, stated, faq_id, question):
    chat = method_chat(monkeypatch)
    chat(stated)
    offered = chat(ASKED)
    assert offered["code"] == "calculator_not_approved" and offered["text"].endswith(f": {question}")
    assert [c["faq_id"] for c in offered["candidates"]] == [faq_id] and labels(offered) == ["ใช่", "ไม่ใช่"]
    assert answered(chat("ใช่")) == [faq_id]


def test_the_method_is_called_approved_only_when_it_is(monkeypatch):
    chat = method_chat(monkeypatch)
    chat("ผมไม่เป็นสมาชิก กบข.")
    assert "วิธีคำนวณที่รับรองไว้หรือไม่" in chat(ASKED)["text"]
    draft = method_chat(monkeypatch, status=PREVIEW_STATUS)
    draft("ผมไม่เป็นสมาชิก กบข.")
    offered = draft(ASKED)
    assert "ต้องการดูวิธีคำนวณหรือไม่" in offered["text"] and "รับรอง" not in offered["text"]
    shown = draft("ใช่")
    assert answered(shown) == ["N"] and shown["answers"][0]["unverified"]  # the answer keeps its own label


def test_without_a_version_for_the_other_group_it_is_as_before(monkeypatch):
    chat = method_chat(monkeypatch, pairs=())
    offered = chat(ASKED)
    assert [c["faq_id"] for c in offered["candidates"]] == ["M"] and labels(offered) == ["ใช่", "ไม่ใช่"]
    assert chat("ใช่")["code"] == "missing:gpf_member"
    assert chat("ไม่เป็น")["code"] == "not_applicable"  # nothing else is known to fit


def test_a_topic_with_one_method_for_everyone_is_offered_as_before(monkeypatch):
    chat = method_chat(monkeypatch)
    offered = chat("ผมส่งเงิน กบข. ได้เท่าไร")
    assert [c["faq_id"] for c in offered["candidates"]] == ["S"] and answered(chat("ใช่")) == ["S"]


def test_no_link_to_the_web_calculator_is_given(monkeypatch):
    chat = method_chat(monkeypatch)
    assert "http" not in chat(ASKED)["text"]


def test_the_pairs_in_the_project_name_two_different_questions():
    pairs = composition.member_versions(PROJECT_ROOT)
    assert pairs and all(len(pair) == 2 and pair[0] != pair[1] for pair in pairs)
    assert len({faq_id for pair in pairs for faq_id in pair}) == 2 * len(pairs)


# ----- B2: asking for a person -----

WAYS = ["ติดต่อเจ้าหน้าที่", "ขอเบอร์ติดต่อ", "คุยกับคนได้ไหม", "เบอร์โทรฝ่ายการเงินเท่าไร", "ขอเบอร์โทรหน่อยครับ",
        "อยากคุยกับคนจริง", "ขอเบอร์เจ้าหน้าที่"]


@pytest.mark.parametrize("said", WAYS)
def test_every_way_of_asking_for_a_person_gets_the_contact_reply(said):
    gateway = build_gateway()
    reply = gateway.chat("u", said)
    assert reply["code"] == "handoff" and reply["text"] == gateway.chat("u2", "ติดต่อเจ้าหน้าที่")["text"]


@pytest.mark.parametrize("said", ["เปลี่ยนเบอร์โทรในแอปตัวอย่างอย่างไร", "ขอเบอร์ฌาปนกิจตัวอย่าง", "คุยกับคนอื่นแล้วเขาว่าได้"])
def test_a_question_that_only_mentions_a_number_or_a_person_is_still_a_question(said):
    assert read(said, []).act != "handoff"


def test_the_reply_carries_the_details_of_the_contact_file():
    reply = build_gateway().chat("u", "ติดต่อเจ้าหน้าที่")
    assert reply["text"] == composition.contact_text(PROJECT_ROOT) != PLACEHOLDER
    for words in ("ตำรวจภูธรภาค 6", "โทร 0 5536 8142", "https://www.gpf.or.th"):
        assert words in reply["text"]
    assert "{p}" not in reply["text"] and len(reply["text"]) < 600


def test_only_what_the_file_says_is_listed():
    text = contact_page.as_text({"units": [{"name": "หน่วยก", "phone": "0 1111 2222", "place": "ที่อยู่สมมติ"},
                                           {"name": "หน่วยข"}, {"name": "หน่วยค", "website": "https://example.test"}]})
    assert text.splitlines()[1:] == ["- หน่วยก โทร 0 1111 2222", "- หน่วยค เว็บไซต์ https://example.test"]
    assert contact_page.as_text({"units": [{"name": "หน่วยข"}]}) == ""


def test_without_a_usable_file_the_setting_s_own_text_is_said(tmp_path):
    assert composition.contact_text(tmp_path) == PLACEHOLDER
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "contact.json").write_text("{", encoding="utf-8")
    assert composition.contact_text(tmp_path) == PLACEHOLDER


def test_a_text_set_by_the_administrator_still_wins():
    gateway = build_gateway()
    assert gateway.execute("config.set", {"communication.contact": "ติดต่อฝ่ายสมมติ"}, role=SYSTEM_ADMIN)["code"] != "invalid_config"
    assert gateway.chat("u", "ขอเบอร์ติดต่อ")["text"] == "ติดต่อฝ่ายสมมติ"


# ----- B3: the greeting and the help say what the bot covers -----

@pytest.mark.parametrize(("said", "code"), [("สวัสดี", "greeting"), ("คุณเป็นใคร ทำอะไรได้บ้าง", "help")])
def test_greeting_and_help_say_the_subject_and_offer_the_other_sections_too(said, code):
    gateway = build_gateway(InMemoryFaqRepository([], [], TOPICS), CLOCK)
    reply = gateway.chat("u", said)
    assert reply["code"] == code and "ตอบเรื่องสิทธิและสวัสดิการเมื่อเกษียณ" in reply["text"]
    assert choices(reply) == (("บำนาญ", "เรื่องบำนาญ"), ("กองทุน กบข.", "เรื่องกบข"),
                              ("รักษาพยาบาล", "เมนูรักษาพยาบาล"), ("ครอบครัวและทายาท", "เมนูครอบครัวและทายาท"))
    assert all(f"- {label}" in reply["text"] for label in labels(reply))  # buttons show on phones only
    assert len(choices(reply)) <= MAX_BUTTONS and all(len(label) <= MAX_LABEL for label in labels(reply))
    for _, value in choices(reply)[2:]:
        assert gateway.chat("u", value)["code"] == "menu_section"


def test_a_section_the_menu_does_not_have_is_not_offered(monkeypatch):
    monkeypatch.setattr(composition, "menu_sections", lambda root: {"เมนูรักษาพยาบาล": {"title": "เลือกได้เลย", "questions": []}})
    reply = build_gateway(InMemoryFaqRepository([], [], TOPICS), CLOCK).chat("u", "สวัสดี")
    assert labels(reply) == ["บำนาญ", "กองทุน กบข.", "รักษาพยาบาล"]


def test_the_other_topic_menus_are_as_before():
    gateway = build_gateway(InMemoryFaqRepository([], [], TOPICS), CLOCK)
    assert labels(gateway.chat("u", "เปรียบเทียบให้หน่อย")) == ["บำนาญ", "กองทุน กบข."]


# ----- B4: a short follow-up about a relative stays with what was just answered -----

CARE = {"CARE": "ใช้สิทธิห้องพยาบาลตัวอย่างได้หรือไม่", "KID": "บุตรใช้สิทธิห้องพยาบาลตัวอย่างได้ถึงอายุเท่าไร",
        "OLD": "บิดามารดาใช้สิทธิห้องพยาบาลตัวอย่างได้หรือไม่", "FEE": "บุตรได้ทุนเล่าเรียนตัวอย่างหรือไม่",
        "MATE": "คู่สมรสใช้สิทธิห้องพยาบาลตัวอย่างได้หรือไม่"}


class Linked(InMemoryFaqRepository):
    def related(self, faq_id: str) -> list[str]:
        return ["OLD", "KID"] if faq_id == "CARE" else []


@pytest.fixture
def care(monkeypatch):
    # MATE is not listed under CARE, but the two are filed in the same section of the menu.
    monkeypatch.setattr(composition, "menu_sections",
                        lambda root: {"เมนูทดสอบ": {"title": "เลือกได้เลย", "questions": ["CARE", "MATE"]}})
    faqs = [synthetic_faq(f, answer=f"คำตอบ {f}") for f in CARE]
    gateway = build_gateway(Linked(faqs, [SearchEntry(f, q) for f, q in CARE.items()], TOPICS), CLOCK)
    return lambda text, user="u1": gateway.chat(user, text)


@pytest.mark.parametrize(("said", "first"), [("แล้วลูกล่ะ", "KID"), ("แล้วพ่อแม่ล่ะครับ", "OLD"), ("แล้วภรรยาล่ะ", "MATE")])
def test_a_relative_named_after_an_answer_is_offered_the_question_filed_with_it(care, said, first):
    assert answered(care(CARE["CARE"])) == ["CARE"]
    reply = care(said)
    assert reply["answers"] == [] and reply["candidates"][0]["faq_id"] == first  # offered, never answered outright
    assert f"1) {CARE[first]}" in "\n".join(blocks(reply))
    assert answered(care("1")) == [first]


def test_without_an_answer_before_it_is_as_before(care):
    reply = care("แล้วลูกล่ะ")
    assert [c["faq_id"] for c in reply["candidates"]][:1] != ["KID"] or reply["code"] != "unsure"
    assert care("แล้วลูกล่ะ", "u2")["code"] == reply["code"]
