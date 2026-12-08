"""Rules found missing by the multi-turn POC (evidence/POC-CONTEXT)."""

import pytest

from p6ri.domain.dialogue import BACK_TO_SELF, TOPIC_LEAD, plain_reply, read


@pytest.mark.parametrize(("message", "meaning"), [
    ("เป็นครับ", "เป็น"), ("ใช่ค่ะ", "ใช่"), ("ไม่ใช่ครับ", "ไม่ใช่"), ("ไม่เป็นนะคะ", "ไม่เป็น"),
    ("ใช่ เป็นสมาชิก", "เป็นสมาชิก"), ("2 ครับผม", "2"), ("ไม่ครับ", "ไม่"),
])
def test_politeness_does_not_change_a_short_reply(message, meaning):
    assert plain_reply(message) == meaning


@pytest.mark.parametrize(("message", "aspect"), [
    ("แล้วจะได้เท่าไหร่", "amount"), ("รับราชการกี่ปีถึงได้ครับ", "eligibility"),
    ("เอาไปค้ำเงินกู้ได้ไหม", "loan"), ("มีสวัสดิการอะไรอีก", "welfare"),
])
def test_follow_up_is_understood_without_naming_the_topic(message, aspect):
    reading = read(message, ())
    assert (reading.aspect, reading.contextual) == (aspect, True)


@pytest.mark.parametrize(("message", "act"), [
    ("ขอหลักฐาน", "source"), ("ขอดูหลักฐานด้วยครับ", "source"), ("กลับไปเรื่องเมื่อกี้", "resume"),
    ("ต้องเตรียมหลักฐานอะไร", "question"), ("ขอบคุณมากครับ", "thanks"),
])
def test_dialogue_acts(message, act):
    assert read(message, ()).act == act


def test_returning_to_oneself_and_announcing_a_topic():
    assert BACK_TO_SELF.match("แล้วของผมเองล่ะ") and not BACK_TO_SELF.match("แล้วภรรยาผมล่ะ")
    assert TOPIC_LEAD.sub("", "อยากถามเรื่องบำนาญ") == "บำนาญ"
    assert TOPIC_LEAD.sub("", "เกี่ยวกับกองทุน") == "กองทุน"
