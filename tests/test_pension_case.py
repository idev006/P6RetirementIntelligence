""""Will I get a pension?": facts read from Thai, fixed rules, and the short conversation around them."""

import json
import re
import sqlite3
from datetime import date

import pytest

from p6ri.adapters.sqlite_store import Database, SqliteSessions
from p6ri.composition import PROJECT_ROOT, BangkokClock, build_gateway, pension_case
from p6ri.domain.eligibility import Case, asks_whether_pension, decide, facts_in, missing
from p6ri.domain.session import Session
from p6ri.domain.thai_text import normalize

RULES = json.loads((PROJECT_ROOT / "config" / "eligibility_rules.json").read_text(encoding="utf-8"))
VALUES = RULES["values"]
KNOWLEDGE = PROJECT_ROOT / "data" / "knowledge" / "knowledge.db"


@pytest.mark.parametrize("case, outcome, path, wait", [
    (Case(48, 23, "resign"), "gratuity", "early", 2),
    (Case(50, 10, "resign"), "pension", "aged", 0),
    (Case(49, 10, "resign"), "gratuity", "early", 1),
    (Case(None, 25, "resign"), "pension", "long_service", 0),
    (Case(40, 24, "resign"), "gratuity", "early", 1),
    (Case(30, 5, "resign"), "none", "early", 20),
    (Case(55, 8, "resign"), "gratuity", "aged", 2),
    (Case(60, 10, "retire"), "pension", "aged", 0),
    (Case(None, 9, "retire"), "gratuity", "aged", 0),
    (Case(None, 12, "disability"), "pension", "disability", 0),
    (Case(None, 3, "abolished"), "gratuity", "abolished", 0),
    (Case(None, 0, "disability"), "none", "short", 0),
    (Case(None, None, "dismissed"), "none", "dismissed", 0),
])
def test_the_rules(case, outcome, path, wait):
    assert not missing(case, VALUES)
    verdict = decide(case, VALUES)
    assert (verdict.outcome, verdict.path, verdict.wait) == (outcome, path, wait)


def test_retiring_later_counts_the_service_until_then():
    verdict = decide(Case(55, 6, "retire"), VALUES)
    assert (verdict.outcome, verdict.case.age, verdict.case.years) == ("pension", 60, 11)


@pytest.mark.parametrize("case, needed", [
    (Case(), "reason"), (Case(50, 10), "reason"), (Case(reason="resign"), "years"),
    (Case(years=20, reason="resign"), "age"), (Case(years=26, reason="resign"), ""),
])
def test_only_what_is_needed_is_asked_for(case, needed):
    assert missing(case, VALUES) == needed


@pytest.mark.parametrize("message, facts", [
    ("ผมอายุ 48 ปี รับราชการมา 23 ปี ถ้าลาออกจะได้บำนาญไหม", Case(48, 23, "resign")),
    ("อายุ ๕๐ อายุราชการ ๑๐ ปี ได้บำนาญไหม", Case(50, 10, "")),
    ("เป็นตำรวจมา 25 ปี ลาออกได้บำนาญไหม", Case(None, 25, "resign")),
    ("อายุราชการ 24 ปี 7 เดือน เกษียณก่อนกำหนดได้ไหม", Case(None, 25, "resign")),
    ("อายุราชการ 24 ปี 5 เดือน", Case(None, 24, "")),
])
def test_facts_are_read_from_thai(message, facts):
    assert facts_in(normalize(message)) == facts


@pytest.mark.parametrize("message", [
    "ผมจะได้บำนาญไหม", "ลาออกได้บำนาญไหม", "อยากออกจากราชการก่อนเกษียณ จะได้เงินรายเดือนไหม",
    "รับราชการมา 12 ปี ลาออกมีสิทธิได้บำเหน็จหรือไม่",
])
def test_a_question_about_ones_own_case(message):
    assert asks_whether_pension(normalize(message))


@pytest.mark.parametrize("message", [
    "รับราชการกี่ปีถึงจะได้บำนาญ", "บำนาญคืออะไร", "ผมจะได้บำนาญเท่าไหร่",
    "รับราชการ 20 ปี ตายแล้วทายาทได้บำเหน็จตกทอดไหม", "อายุ 70 รับบำเหน็จดำรงชีพได้ไหม",
    "รับบำนาญแล้วเบิกค่ารักษาได้ไหม",
])
def test_other_questions_are_left_to_the_library(message):
    assert not asks_whether_pension(normalize(message))


def say(gateway, text, user="u1"):
    return gateway.chat(user, text)


def test_the_example_with_a_what_if():
    bot = build_gateway(preview=True)
    first = say(bot, "ผมอายุ 48 ปี รับราชการมา 23 ปี ถ้าลาออกจะได้บำนาญไหม")
    assert first["code"] == "pension_verdict:gratuity"
    assert "ผลทดลอง" in first["text"] and "มาตรา 47" in first["text"]
    assert first["choices"][0]["value"] == "ถ้ารออีก 2 ปีล่ะ"
    later = say(bot, "ถ้ารออีก 2 ปีล่ะ")
    assert later["code"] == "pension_verdict:pension"
    assert "อายุ 50 ปี · อายุราชการ 25 ปี" in later["text"]


def test_missing_facts_are_asked_one_at_a_time():
    bot = build_gateway(preview=True)
    assert say(bot, "ผมจะได้บำนาญไหม")["code"] == "pension_ask:reason"
    assert say(bot, "ลาออกครับ")["code"] == "pension_ask:years"
    assert say(bot, "8")["code"] == "pension_ask:age"
    done = say(bot, "45 ปี")
    assert done["code"] == "pension_verdict:none" and "{p}" not in done["text"]


def test_age_and_service_alone_do_not_decide_without_the_reason():
    bot = build_gateway(preview=True)
    asked = say(bot, "อายุ 50 อายุราชการ 10 ปี ได้บำนาญไหม")
    assert asked["code"] == "pension_ask:reason"
    assert [c["value"] for c in asked["choices"]] == ["ลาออก", "เกษียณ", "ทุพพลภาพ", "ยุบตำแหน่ง"]
    for choice in asked["choices"]:  # every button is understood
        other = build_gateway(preview=True)
        say(other, "อายุ 50 อายุราชการ 10 ปี ได้บำนาญไหม")
        assert say(other, choice["value"])["code"] == "pension_verdict:pension"


def test_a_non_member_is_shown_the_other_law():
    reply = say(build_gateway(preview=True), "ผมไม่ได้เป็นสมาชิก กบข. รับราชการ 26 ปี ลาออกได้บำนาญไหม")
    assert "พ.ร.บ.บำเหน็จบำนาญ 2494 มาตรา 14" in reply["text"] and "พ.ร.บ.กบข." not in reply["text"]


def test_another_subject_ends_the_case():
    bot = build_gateway(preview=True)
    say(bot, "ผมจะได้บำนาญไหม")
    assert not say(bot, "สวัสดีครับ")["code"].startswith("pension")
    assert not say(bot, "ลาออก")["code"].startswith("pension")


def test_unapproved_rules_are_not_used_outside_test_mode():
    assert pension_case(PROJECT_ROOT, date(2026, 12, 11), preview=False) is None
    assert pension_case(PROJECT_ROOT, date(2026, 12, 11), preview=True)
    assert not say(build_gateway(), "ผมจะได้บำนาญไหม")["code"].startswith("pension")


def test_the_case_survives_a_restart(tmp_path):
    store = SqliteSessions(Database(tmp_path / "s.db"), BangkokClock())
    store.save("u", Session(case={"age": 48, "waiting": "years"}, updated=date.today()))
    assert store.get("u").case == {"age": 48, "waiting": "years"}


@pytest.mark.skipif(not KNOWLEDGE.is_file(), reason="the document library is not on this computer")
def test_every_quote_is_in_the_law_as_stored():
    squeeze = lambda text: re.sub(r"\s+", "", text)
    connection = sqlite3.connect(f"file:{KNOWLEDGE.as_posix()}?mode=ro", uri=True)
    for key, section in RULES["sections"].items():
        rows = connection.execute(
            "SELECT s.text FROM sections s JOIN document_versions v ON v.id = s.document_version_id "
            "WHERE v.document_id = ? AND s.number = ?", (section["document"], section["number"]))
        assert any(squeeze(section["quote"]) in squeeze(text) for (text,) in rows), key
    connection.close()


def test_every_path_cites_sections_that_exist():
    for path in RULES["paths"].values():
        assert set(path["member"] + path["non_member"]) <= set(RULES["sections"])


# Wordings the team found being read wrongly on 2026-12-11.
@pytest.mark.parametrize("question, code, shown", [
    ("ลาออกก่อนอายุ 50 แต่รับราชการ 20 ปี ได้บำนาญไหม", "pension_verdict:gratuity", "อายุไม่ถึง 50 ปี"),
    ("อายุยังไม่ถึง 50 รับราชการ 12 ปี ลาออกได้บำนาญไหม", "pension_verdict:gratuity", "อายุไม่ถึง 50 ปี"),
    ("ลาออกก่อนอายุ 50 แต่รับราชการ 26 ปี ได้บำนาญไหม", "pension_verdict:pension", "อายุราชการ 26 ปี"),
    ("อีก 2 ปีเกษียณ ตอนนี้รับราชการมา 8 ปี จะได้บำนาญไหม", "pension_verdict:pension", "อายุราชการเมื่อเกษียณ 10 ปี"),
    ("ยังไม่อยากลาออก แต่อยากรู้ว่าเกษียณแล้วได้บำนาญไหม ตอนนี้อายุ 58 ทำงานมา 8 ปี",
     "pension_verdict:pension", "อายุราชการเมื่อเกษียณ 10 ปี"),
    ("อายุ 49 ปี ทำราชการมายี่สิบห้าปีแล้ว ลาออกได้บำนาญไหม", "pension_verdict:pension", "อายุราชการ 25 ปี"),
])
def test_wordings_that_were_read_wrongly(question, code, shown):
    reply = say(build_gateway(preview=True), question)
    assert reply["code"] == code and shown in reply["text"]
    assert "รออีก" not in reply["text"] or "อายุไม่ถึง" not in reply["text"]  # no waiting time from an unknown age


@pytest.mark.parametrize("question", [
    "รับราชการ 30 ปี อายุ 55 ลาออกระหว่างถูกสอบวินัยร้ายแรง ได้บำนาญไหม",
    "อายุ 55 ทำงานมา 5 ปีก่อนลาออกไปเอกชน แล้วกลับมารับราชการอีก 6 ปี ได้บำนาญไหม",
    "รับราชการ 20 ปี ถูกปลดออก ได้บำนาญไหม",
])
def test_what_the_rules_do_not_cover_is_sent_to_a_person(question):
    reply = say(build_gateway(preview=True), question)
    assert reply["code"] == "pension_staff" and "ฝ่ายกำลังพล" in reply["text"] and "{p}" not in reply["text"]


def test_a_complication_mentioned_later_withdraws_the_case():
    bot = build_gateway(preview=True)
    say(bot, "ผมจะได้บำนาญไหม")
    assert say(bot, "ตอนนี้ถูกสอบวินัยอยู่")["code"] == "pension_staff"


def test_years_in_words_answer_the_question_asked():
    bot = build_gateway(preview=True)
    say(bot, "ผมจะได้บำนาญไหม")
    say(bot, "ลาออก")
    assert say(bot, "ยี่สิบห้าปี")["code"] == "pension_verdict:pension"
    other = build_gateway(preview=True)
    say(other, "ผมจะได้บำนาญไหม")
    say(other, "ลาออก")
    assert say(other, "สามสิบ")["code"] == "pension_verdict:pension"
