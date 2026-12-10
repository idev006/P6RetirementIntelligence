"""The LINE menu: every button leads somewhere, and a section lists questions that can be tapped."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import line_richmenu  # noqa: E402
import pytest  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeRepository  # noqa: E402
from p6ri.adapters.memory import InMemorySessions  # noqa: E402
from p6ri.composition import build_gateway  # noqa: E402
from p6ri.domain.dialogue import family_overview  # noqa: E402
from p6ri.domain.thai_text import normalize  # noqa: E402
from test_knowledge_db import CLOCK, QUESTION, approve, base  # noqa: E402,F401

CONFIG = json.loads((ROOT / "config" / "menu.json").read_text(encoding="utf-8"))


def test_every_button_has_a_reply():
    sections = {normalize(k) for k in CONFIG["sections"]}
    for entry in (s for row in CONFIG["buttons"] for s in row):
        say = entry["say"] if isinstance(entry, dict) else entry
        assert normalize(say) in sections or build_gateway().chat("u", say)["code"] == "handoff", say


def test_the_squares_cover_the_picture_without_overlapping():
    menu = line_richmenu.definition(CONFIG)
    areas = [a["bounds"] for a in menu["areas"]]
    assert len(areas) == 6 and sum(a["width"] * a["height"] for a in areas) == 2500 * 1686
    assert (ROOT / CONFIG["image"]).stat().st_size < 1_000_000  # LINE's limit


def test_buttons_open_web_pages_only_while_their_address_is_known(tmp_path):
    (tmp_path / "data" / "state").mkdir(parents=True)
    (tmp_path / "data" / "state" / "tunnel.log").write_text(
        "https://api.trycloudflare.com https://old-one-here.trycloudflare.com https://new-one-here.trycloudflare.com")
    assert line_richmenu.links(tmp_path) == {"contact": "https://new-one-here.trycloudflare.com/contact"}
    actions = [a["action"] for a in line_richmenu.definition(CONFIG, line_richmenu.links(tmp_path))["areas"]]
    assert actions[5] == {"type": "uri", "label": "ติดต่อเจ้าหน้าที่",
                          "uri": "https://new-one-here.trycloudflare.com/contact"}
    assert actions[4]["type"] == "message"  # no calculator running: the bot answers instead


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


@pytest.mark.parametrize(("asked", "whose"), [
    ("หลังจากที่ผมเกษียณ พ่อแม่ของผมยังได้รับสวัสดิการหรือไม่ อะไรบ้าง", "บิดามารดา"),
    ("ภรรยาผมมีสวัสดิการอะไรบ้าง", "คู่สมรส"),
    ("ลูกได้สิทธิอะไรบ้างครับ", "บุตร"),
    ("หลังจากเกษียณจะได้รับสวัสดิการในด้านใดบ้าง พ่อแม่บุตรภรรยายังได้รับสวัสดิการหรือไม่", "ครอบครัว"),
    ("พ่อแม่ใช้สิทธิรักษาพยาบาลได้ไหม", ""),  # one benefit: the search answers it
    ("แม่ผมใช้สิทธิได้ไหม", ""),
    ("ผู้รับบำนาญมีสวัสดิการอะไรบ้าง", ""),
])
def test_a_broad_question_about_relatives_gets_their_list(asked, whose):
    assert family_overview(asked) == whose
    if whose:
        assert f"ภาพรวม{whose}" in CONFIG["sections"]
