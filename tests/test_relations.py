"""Relations between sections and FAQ. All content is made up."""

import pytest

import relate
from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.memory import InMemorySessions, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import Evidence, SearchEntry, Topic
from p6ri.domain.relations import Item, document_kind, related, section_numbers
from p6ri.presentation import view
from test_knowledge_db import CLOCK, base, document  # noqa: F401

LAW = ("มาตรา ๑ ผู้ยืมมีสิทธิยืมอุปกรณ์สมมติตามมาตรา ๒\n"
       "มาตรา ๒ ค่าปรับสมมติคำนวณตามที่กำหนด ทั้งนี้ ภายใต้มาตรา ๑")


@pytest.mark.parametrize(("text", "numbers"), [
    ("ตามมาตรา ๔๙ และมาตรา ๕๓", ["49", "53"]), ("มาตรา ๕๗/๓, ๕๗/๔ หรือ ๕๗/๕", ["57/3", "57/4", "57/5"]),
    ("ม.48 วรรคสอง", ["48"]), ("ไม่มีการอ้าง ๒๕๕๓", []),
])
def test_section_numbers(text, numbers):
    assert section_numbers(text) == numbers


def test_document_kind_and_related_order():
    assert [document_kind(t) for t in ("พ.ร.บ.ก", "กฎกระทรวงข", "คู่มือค", "อื่น")] == [
        "act", "ministerial", "manual", "other"]
    items = [Item("how", "t", "amount", sections=("d:2",)), Item("can", "t", "eligibility", sections=("d:1",)),
             Item("other", "u", "definition", sections=("d:9",))]
    assert related(items, {"d:1": ["d:2"]}) == {"how": ["can"], "can": ["how"], "other": []}


@pytest.fixture
def built(base):  # noqa: F811
    base.set_topics([Topic("gear", "อุปกรณ์", ("อุปกรณ์", "ค่าปรับ"))])
    document(base, "พ.ร.บ.สมมติ")
    for faq_id, question, section, aspect in (("CAN", "ยืมอุปกรณ์ได้ไหม", "๑", "eligibility"),
                                              ("HOW", "ค่าปรับคิดอย่างไร", "๒", "amount")):
        base.register(SearchEntry(faq_id, question, (), "gear", aspect), "หมวด", 1)
        evidence = (Evidence("พ.ร.บ.สมมติ", f"มาตรา {section}", "q", False),)
        base.add_version(synthetic_faq(faq_id, answer=f"คำตอบ {faq_id}", evidence=evidence), question)
    counts = relate.build(base, {"พ.ร.บ.สมมติ": LAW})
    return base, counts


def test_index_references_citations_and_impact(built):
    base, counts = built
    assert (counts["sections"], counts["references"], counts["citations"]) == (2, 2, 2)
    assert base.related("CAN") == ["HOW"] and base.related("HOW") == ["CAN"]
    assert base.impact("พ.ร.บ.สมมติ", "2") == [("CAN", "ผ่านมาตรา 1"), ("HOW", "อ้างโดยตรง")]


def test_answer_offers_related_questions_that_can_be_asked(built):
    base, _ = built
    gateway = build_gateway(KnowledgeRepository(base, preview=True), CLOCK, preview=True,
                            sessions=InMemorySessions())
    reply = gateway.chat("u", "ยืมอุปกรณ์ได้ไหม")
    assert [c["value"] for c in reply["choices"]] == ["ค่าปรับคิดอย่างไร"]
    shown = view.components(reply)
    assert "ค่าปรับคิดอย่างไร" in shown[-2].text and type(shown[-2]).__name__ == "Related"
    assert gateway.chat("u", reply["choices"][0]["value"])["answers"][0]["faq_id"] == "HOW"


def test_held_items_are_not_suggested(built):
    base, _ = built
    base.hold("HOW", "suspended", "ผู้ดูแล")
    gateway = build_gateway(KnowledgeRepository(base, preview=True), CLOCK, preview=True)
    assert gateway.chat("u", "ยืมอุปกรณ์ได้ไหม")["choices"] == []
