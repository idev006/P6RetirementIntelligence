"""Fixes from the large simulation: long stories, a greeting before a question, and a family question outside the pension topics."""

from p6ri.domain.dialogue import MAX_QUESTION, without_greeting
from p6ri.composition import build_gateway


def test_a_long_story_up_to_the_limit_is_read_and_only_longer_is_refused():
    gateway = build_gateway()
    story = "ดิฉันเพิ่งเสียสามีไปค่ะ " + "เล่าเรื่องราวต่างๆ ให้ฟัง " * 25  # more than 300, less than the limit
    assert 300 < len(story) < MAX_QUESTION
    assert gateway.chat("u1", story)["code"] != "invalid_question"
    assert gateway.chat("u2", "ก" * (MAX_QUESTION + 1))["code"] == "invalid_question"


def test_a_greeting_in_front_of_a_question_is_not_a_greeting():
    assert without_greeting("สวัสดีครับ ผมเกษียณมา 3 ปี อยากทราบเรื่อง ช.ค.บ.") == "ผมเกษียณมา 3 ปี อยากทราบเรื่อง ช.ค.บ."
    assert without_greeting("Hello, my father is a retired police officer") == "my father is a retired police officer"
    for only in ("สวัสดี", "สวัสดีครับ", "สวัสดีค่ะ", "hello", "หวัดดี"):
        assert without_greeting(only) == only
    gateway = build_gateway()
    assert gateway.chat("g1", "สวัสดีครับ")["code"] == "greeting"
    assert gateway.chat("g2", "สวัสดีครับ ผมเกษียณมา 3 ปี อยากทราบเรื่อง ช.ค.บ. ว่าได้ทุกคนไหม")["code"] != "greeting"
