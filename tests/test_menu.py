"""The LINE menu: every button leads somewhere, and a section lists questions that can be tapped."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import line_richmenu  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeRepository  # noqa: E402
from p6ri.adapters.memory import InMemorySessions  # noqa: E402
from p6ri.composition import build_gateway  # noqa: E402
from p6ri.domain.thai_text import normalize  # noqa: E402
from test_knowledge_db import CLOCK, QUESTION, approve, base  # noqa: E402,F401

CONFIG = json.loads((ROOT / "config" / "menu.json").read_text(encoding="utf-8"))


def test_every_button_has_a_reply():
    sections = {normalize(k) for k in CONFIG["sections"]}
    for say in (s for row in CONFIG["buttons"] for s in row):
        assert normalize(say) in sections or build_gateway().chat("u", say)["code"] == "handoff", say


def test_the_squares_cover_the_picture_without_overlapping():
    menu = line_richmenu.definition(CONFIG)
    areas = [a["bounds"] for a in menu["areas"]]
    assert len(areas) == 6 and sum(a["width"] * a["height"] for a in areas) == 2500 * 1686
    assert (ROOT / CONFIG["image"]).stat().st_size < 1_000_000  # LINE's limit


def test_a_section_lists_only_questions_that_can_be_answered_and_one_tap_answers(base, monkeypatch):  # noqa: F811
    import p6ri.composition as composition
    base.release([("A", approve(base))], "หัวหน้า")
    monkeypatch.setattr(composition, "menu_sections",
                        lambda root: {"เมนูทดสอบ": {"title": "เลือกได้เลย", "questions": ["A", "NOT-THERE"]}})
    gateway = build_gateway(KnowledgeRepository(base), CLOCK, sessions=InMemorySessions())
    listed = gateway.chat("u", "เมนูทดสอบ")
    assert listed["code"] == "menu_section" and [c["value"] for c in listed["choices"]] == [QUESTION]
    assert gateway.chat("u", listed["choices"][0]["value"])["answers"][0]["faq_id"] == "A"
    gateway.chat("u", "เมนูทดสอบ")
    assert gateway.chat("u", "1")["answers"][0]["faq_id"] == "A"
