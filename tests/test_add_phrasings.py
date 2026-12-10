"""The filter on AI-written ways of asking, and adding and removing them."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import add_phrasings as tool  # noqa: E402
from test_knowledge_db import base  # noqa: E402,F401

KNOWN = {"A": ["ยืมเก้าอี้สมมติได้กี่วัน"], "B": ["จองห้องประชุมสมมติต้องทำอย่างไร"]}


def sift(*proposals):
    return tool.sift([{"faq_id": f, "phrasings": list(t)} for f, t in proposals], KNOWN)


def test_a_new_wording_of_its_own_faq_is_kept():
    assert sift(("A", ["อยากขอใช้ที่นั่งนานแค่ไหนได้บ้าง"]))[0] == [("A", "อยากขอใช้ที่นั่งนานแค่ไหนได้บ้าง")]


def test_a_wording_that_reads_like_another_faq_is_dropped():
    kept, dropped = sift(("A", ["จองห้องประชุมสมมติต้องทำอย่างไรดี"]))
    assert kept == [] and dropped["reads like another faq"] == 1


def test_repeats_personal_data_and_shared_wordings_are_dropped():
    kept, dropped = sift(("A", ["ยืมเก้าอี้สมมติได้กี่วัน", "เบอร์ผม 081-234-5678 ยืมได้ไหม", "สั้นไป",
                               "ขอสอบถามเรื่องของใช้หน่อย"]), ("B", ["ขอสอบถามเรื่องของใช้หน่อย"]), ("Z", ["อะไรก็ได้สักอย่างหนึ่ง"]))
    assert kept == []
    assert dropped == {"already there": 1, "personal data": 1, "too short or long": 1, "proposed for two": 2,
                       "unknown faq": 1}


def test_added_wordings_are_drafts_and_can_be_removed(base):  # noqa: F811
    pairs = [("A", "ขอใช้สถานที่ได้ยังไง")]
    assert base.add_drafted_phrasings(pairs) == 1 and base.add_drafted_phrasings(pairs) == 0
    assert "ขอใช้สถานที่ได้ยังไง" in base.phrasings()["A"]
    assert base.change_token() > 0
    assert base.remove_drafted_phrasings(pairs) == 1
    assert "ขอใช้สถานที่ได้ยังไง" not in base.phrasings()["A"]
