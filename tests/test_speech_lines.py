"""A line break from the printed page is not a pause: the voice must not stop in the middle of a word."""

from p6ri.adapters.speech_google import SENTENCE_CHARACTERS, sentences
from p6ri.adapters.speech_text import speech_text, unwrap


def test_a_word_cut_by_the_page_is_joined():
    assert unwrap("เงินเดือนเฉลี่ยหก\nสิบเดือนสุดท้าย") == "เงินเดือนเฉลี่ยหกสิบเดือนสุดท้าย"
    assert unwrap("ผู้นั้นได้\nรับ") == "ผู้นั้นได้รับ"


def test_real_breaks_stay():
    for text in ("สิทธิมีดังนี้\n(1) บำนาญ", "ได้บำนาญ\nถ้าลาออก", "ได้บำนาญ\n\n- เงื่อนไข", "ครบสิบปี\nในกรณีที่ตาย"):
        assert "\n" in unwrap(text), text


def test_the_letter_copied_as_two_is_one():
    assert speech_text("บํานาญ") == "บำนาญ"


def test_no_stop_inside_the_formula():
    said = sentences(speech_text("การคำนวณบำนาญให้คำนวณจากอัตราเงินเดือนเฉลี่ยหก\nสิบเดือนสุดท้ายคูณด้วยเวลาราชการ หารด้วยห้าสิบ"))
    assert "หกสิบเดือน" in said and "หก สิบ" not in said and "หก. สิบ" not in said


def test_a_very_long_run_breathes_before_a_joining_word():
    long = "ผู้ได้รับบำนาญปกติ" * 4 + "หรือผู้ได้รับบำนาญพิเศษ" * 4
    parts = sentences(long).split(". ")
    assert len(parts) > 1 and all(len(p) <= SENTENCE_CHARACTERS for p in parts)
    assert parts[1].startswith("หรือ") and "".join(parts) == long
