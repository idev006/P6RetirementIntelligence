"""Asking the core engine from a file of cases. All content is made up."""

import json
from datetime import date

import ask_core

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.composition import build_gateway
from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry
from test_knowledge_db import base  # noqa: F401


def test_each_case_is_a_new_person_and_the_turns_are_one_conversation(base, tmp_path):  # noqa: F811
    base.register(SearchEntry("C99-001", "ยืมเก้าอี้สมมติได้กี่วัน", ("ขอยืมเก้าอี้",)), "หมวดทดสอบ", 1)
    base.add_version(FaqVersion("C99-001", 0, "ยืมได้ครั้งละ 7 วัน", (Evidence("เอกสารสมมติ", "ข้อ 1", "ยืมได้ครั้งละ 7 วัน", False),), "draft", date.min, None),
                     "ยืมเก้าอี้สมมติได้กี่วัน", "AI-ร่างคำตอบ (Fable 5.2)")
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True)
    stages = {r["faq_id"]: r["stage"] for r in base.listing()}
    cases = [{"id": "S1", "persona": "คนสมมติ", "topic": "ยืมเก้าอี้", "turns": ["ยืมเก้าอี้สมมติได้กี่วัน", "แล้วต้องคืนที่ไหน"]},
             {"id": "S2", "turns": ["วันนี้อากาศเป็นยังไง"]}]
    done = ask_core.run(cases, gateway, stages)
    first = done[0]
    assert first["persona"] == "คนสมมติ" and len(first["replies"]) == 2  # extra keys are kept, one reply per turn
    answered = first["replies"][0]
    assert answered["answers"][0]["faq_id"] == "C99-001" and answered["answers"][0]["stage"] == "ai_draft"
    assert "candidates" in answered and answered["seconds"] >= 0
    assert done[1]["replies"][0]["code"] == "out_of_scope" and not done[1]["replies"][0]["answers"]
    json.dumps(done, ensure_ascii=False)  # all of it can be written as lines
