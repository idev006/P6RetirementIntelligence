"""Fixes from the large simulation: long stories, a greeting before a question, and a family question outside the pension topics."""

from p6ri.domain.dialogue import MAX_QUESTION, without_greeting
from p6ri.composition import build_gateway
from test_knowledge_db import base  # noqa: F401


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


def test_in_scope_words_that_the_topic_list_does_not_know_are_not_refused_as_out_of_scope():
    gateway = build_gateway()
    for n, text in enumerate(("ได้เครื่องราชมาหลายปีแล้วแต่ยังไม่ได้ใบประกาศเลย ไปตามที่ไหน", "ผมอายุ 58 แล้วไม่เคยสมัครฌาปนกิจเลย สมัครทันไหม",
                              "สามีเสีย มีหนี้สหกรณ์ตำรวจอยู่ ต้องใช้หนี้แทนไหม", "เดือนนี้บำนาญยังไม่เข้าเลย")):
        assert gateway.chat(f"in{n}", text)["code"] != "out_of_scope", text


def test_everyday_things_stay_out_of_scope_and_a_short_follow_up_belongs_to_its_conversation():
    gateway = build_gateway()
    for n, text in enumerate(("ขอสูตรแกงเขียวหวานไก่แบบโบราณหน่อยค่ะ", "วันนี้ทองคำแท่งบาทละเท่าไหร่", "เล่ามุกตลกให้ฟังหน่อย")):
        assert gateway.chat(f"out{n}", text)["code"] == "out_of_scope", text
    assert gateway.chat("fresh", "แล้วถ้ารออีก 4 เดือนล่ะ")["code"] == "out_of_scope"  # no conversation: nothing to continue


def test_a_short_follow_up_after_an_answer_is_not_out_of_scope(base):  # noqa: F811
    from test_load_core import gateway_for

    gateway, _ = gateway_for(base)
    assert gateway.chat("talk", "ยืมเก้าอี้สมมติได้กี่วัน")["answers"]
    assert gateway.chat("talk", "แล้วถ้ารออีก 4 เดือนล่ะ")["code"] != "out_of_scope"
    assert gateway.chat("other", "แล้วถ้ารออีก 4 เดือนล่ะ")["code"] == "out_of_scope"


def test_a_conversation_that_is_about_the_subject_goes_on_even_when_nothing_could_be_answered():
    gateway = build_gateway()
    assert gateway.chat("c", "สามีเสียแล้วต้องทำอะไรบ้างเกี่ยวกับบำนาญ ไม่ทราบเลยค่ะ")["code"] != "out_of_scope"
    assert gateway.chat("c", "แล้วต้องรอนานไหมคะ")["code"] != "out_of_scope"
    assert gateway.chat("c", "ขอสูตรแกงเขียวหวาน")["code"] == "out_of_scope"  # and leaving the subject is still noticed
    assert gateway.chat("c", "แล้วต้องรอนานไหมคะ")["code"] == "out_of_scope"
