"""Closing a subject or asking for the next one. Content is made up."""

import pytest

from p6ri.composition import build_gateway
from p6ri.domain.dialogue import read

PHRASES = ("คำถามต่อไป", "คำถามต่อไปครับ", "ข้อต่อไป", "เรื่องอื่น", "ขอถามเรื่องอื่นหน่อย", "ถามอย่างอื่น",
           "เรื่องนี้จบ", "จบเรื่องนี้", "จบแล้ว", "จบ", "พอแล้ว", "พอแค่นี้", "แค่นี้ก่อนค่ะ", "ไม่มีคำถามแล้ว",
           "โอเค จบ")
QUESTIONS = ("จบปริญญาตรีแล้วเบิกค่าเล่าเรียนได้ไหม", "คำถามต่อไปนี้เบิกได้ไหม", "เรื่องอื่นที่ต้องเตรียมมีอะไร",
             "จบการจองห้องแล้วต้องทำอะไร", "พอแล้วหรือยังสำหรับเอกสาร")


@pytest.mark.parametrize("phrase", PHRASES)
def test_closing_phrases_are_understood(phrase):
    assert read(phrase, ()).act == "done"


@pytest.mark.parametrize("question", QUESTIONS)
def test_a_real_question_with_the_same_words_is_not_swallowed(question):
    assert read(question, ()).act != "done"


def test_the_subject_is_forgotten_and_the_next_one_can_be_asked():
    gateway = build_gateway()
    gateway.chat("u", "จองห้องประชุมยังไง")
    reply = gateway.chat("u", "เรื่องนี้จบครับ")
    assert reply["code"] == "done" and reply["text"].startswith("รับทราบครับ")
    assert gateway.chat("u", "ขอดูหลักฐาน")["code"] == "no_context"
