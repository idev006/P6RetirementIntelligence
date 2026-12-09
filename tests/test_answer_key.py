"""The sentences that answer come first, verbatim; the whole text is one tap away."""

from dataclasses import replace

import pytest

from knowledge import key_of
from p6ri.adapters.memory import InMemoryFaqRepository, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import PREVIEW_STATUS, SearchEntry, content_hash
from p6ri.presentation.view import KEY_LEAD, blocks, listening_text

ANSWER = "ผู้ยืมต้องยื่นใบยืมก่อน\nยืมได้ครั้งละไม่เกิน 7 วัน\n" + "เงื่อนไขอื่นสมมติ " * 60 + "จบข้อความท้ายสุด"


def gateway(key):
    faq = synthetic_faq("K", answer=ANSWER, key=key, status=PREVIEW_STATUS)
    return build_gateway(InMemoryFaqRepository([faq], [SearchEntry("K", "ยืมของได้กี่วัน")]), preview=True)


def test_the_key_is_shown_first_and_the_full_text_on_request():
    target = gateway("ยืมได้ครั้งละไม่เกิน 7 วัน")
    first = target.chat("u", "ยืมของได้กี่วัน")
    shown = blocks(first)
    assert KEY_LEAD in shown and "ยืมได้ครั้งละไม่เกิน 7 วัน" in shown and ANSWER not in shown
    assert first["choices"][0]["label"] == "ดูตัวบทเต็ม" and any("อ้างอิง 1" in b for b in shown)
    assert listening_text(first).endswith("ไม่เกิน 7 วัน")  # short enough to be heard
    full = target.chat("u", "ดูตัวบทเต็ม")
    assert ANSWER in blocks(full) and KEY_LEAD not in blocks(full)
    assert listening_text(full) == ""  # the whole text is too long to be read aloud


def test_without_a_key_nothing_changes():
    reply = gateway("").chat("u", "ยืมของได้กี่วัน")
    assert ANSWER in blocks(reply) and not any(c["label"] == "ดูตัวบทเต็ม" for c in reply["choices"])


def test_only_a_much_shorter_verbatim_part_is_accepted():
    assert key_of(ANSWER, "ยืมได้ครั้งละ", "7 วัน") == "ยืมได้ครั้งละไม่เกิน 7 วัน"
    for start, end in (("ไม่มีในคำตอบ", "7 วัน"), ("เงื่อนไขอื่น", "สมมติ "), ("ผู้ยืมต้อง", "ท้ายสุด")):
        with pytest.raises(ValueError):
            key_of(ANSWER, start, end)
    assert content_hash(synthetic_faq("K", answer=ANSWER)) != content_hash(replace(synthetic_faq("K", answer=ANSWER), key="ก"))


def test_a_cut_just_before_an_exception_is_refused():
    answer = "ผู้ยืมได้รับของ เว้นแต่ของหมด " + "ข้อความอื่นสมมติ " * 20
    with pytest.raises(ValueError, match="exception"):
        key_of(answer, "ผู้ยืมได้", "รับของ")
    assert key_of(answer, "ผู้ยืมได้", "เว้นแต่ของหมด").endswith("ของหมด")
