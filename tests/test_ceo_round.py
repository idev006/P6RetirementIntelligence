"""How round 1 of the CEO test scores a question."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ceo_round  # noqa: E402


def reply(*faqs):
    return {"answers": [{"faq_id": f} for f in faqs]}


def case(first, *taps):
    return {"expect_faq": "A", "first": first, "taps": list(taps)}


def test_answered_at_once():
    assert ceo_round.score(case(reply("A"))) == "direct"


def test_reached_with_one_button():
    assert ceo_round.score(case(reply(), reply(), reply("A"))) == "one_tap"


def test_another_answer_at_once_is_wrong():
    assert ceo_round.score(case(reply("B"))) == "wrong"


def test_no_button_leads_there():
    assert ceo_round.score(case(reply(), reply("B"))) == "miss"
