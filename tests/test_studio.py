"""The studio engine: its rules and who may do what. All content is made up."""

import json

import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.composition import build_gateway
from p6ri.domain.faq import SearchEntry
from test_knowledge_db import base  # noqa: F401

ANSWER = "ยืมเก้าอี้ได้ครั้งละ 7 วัน และต้องคืนที่ห้องพัสดุสมมติ"
EVIDENCE = [{"document": "เอกสารสมมติ", "locator": "ข้อ 1", "quote": "ยืมได้ครั้งละ 7 วัน"}]


@pytest.fixture
def desk(base):  # noqa: F811
    base.add_document("d1", "เอกสารสมมติ", "0" * 64, "none")
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base)

    def call(name, role="head", **payload):
        return gateway.execute(name, {k: str(v) for k, v in payload.items()}, role=role)

    return base, gateway, call


def new_item(call, **over):
    code = dict(call("studio.get")["data"]["categories"]).popitem()[0]
    fields = {"question": "ยืมเก้าอี้สมมติได้กี่วัน", "category": code, "answer": ANSWER, "by": "ก",
              "evidence": json.dumps(EVIDENCE), "phrasings": "ยืมเก้าอี้\nขอยืมเก้าอี้"} | over
    return call("studio.save", **fields)


def test_each_role_can_do_only_what_it_is_for(desk):
    _, _, call = desk
    code = new_item(call, by="ก")["data"]["id"]
    assert call("studio.list", role="")["code"] == "forbidden"
    assert call("studio.list", role="stranger")["code"] == "forbidden"
    assert call("studio.list", role="writer")["code"] == "ok"
    assert call("studio.save", role="writer", question="x", by="ก")["code"] != "forbidden"
    for action in ("approve", "return", "remove", "restore"):
        assert call(f"studio.{action}", role="writer", id=code, version=1, by="ข")["code"] == "forbidden"
    for action in ("publish", "certify"):
        assert call(f"studio.{action}", role="reviewer", id=code, version=1, by="ข")["code"] == "forbidden"
    assert call("studio.approve", role="reviewer", id=code, version=1, by="ข")["code"] == "ok"
    assert "ต้องเป็นหัวหน้าผู้ตรวจ" in call("studio.publish", role="reviewer", id=code, version=1, by="ข")["text"]
    assert "studio.list" not in build_gateway().execute("core.commands")["text"]


def test_create_edit_approve_publish_retire_and_restore(desk):
    base, gateway, call = desk
    saved = new_item(call)
    code = saved["data"]["id"]
    assert saved["code"] == "ok" and code.endswith("-901")
    item = call("studio.get", id=code)["data"]["item"]
    assert item["answer"] == ANSWER and item["stage"] == "expert_draft"
    # the running bot sees it without a restart
    assert gateway.chat("u1", "ยืมเก้าอี้สมมติได้กี่วัน")["answers"][0]["text"] == ANSWER

    assert "คนละคน" in call("studio.approve", id=code, version=1, by="ก")["text"]
    assert call("studio.approve", id=code, version=1, by="ข")["code"] == "ok"
    assert "รับรอง" in call("studio.publish", id=code, version=1, by="ข")["text"]
    call("studio.certify", id="d1", by="หัวหน้า")
    assert call("studio.publish", id=code, version=1, by="ข")["code"] == "ok"

    changed = call("studio.save", id=code, version=1, question="ยืมเก้าอี้สมมติได้นานแค่ไหน",
                   answer=ANSWER + " ครับ", by="ก", evidence=json.dumps(EVIDENCE), phrasings="ยืมเก้าอี้")
    assert changed["code"] == "ok"
    assert base.current(code).answer == ANSWER  # people keep the published one until approved
    assert base.phrasings()[code] == ["ยืมเก้าอี้"]

    call("studio.remove", id=code, by="ข")
    assert not gateway.chat("u2", "ยืมเก้าอี้สมมติได้นานแค่ไหน")["answers"]
    assert call("studio.get", id=code)["data"]["item"]["stage"] == "held"
    call("studio.restore", id=code, by="ข")
    assert call("studio.get", id=code)["data"]["item"]["stage"] == "expert_draft"


def test_mistakes_save_nothing_and_are_explained(desk):
    base, _, call = desk
    before = base.counts()
    for change, words in (({"by": ""}, "ชื่อ"), ({"question": ""}, "คำถาม"), ({"category": ""}, "หมวด"),
                          ({"key": "ไม่มีในคำตอบ"}, "ตรงตัว"),
                          ({"evidence": json.dumps([{"document": "x"}])}, "3 ช่อง")):
        result = new_item(call, **change)
        assert result["kind"] == "error" and words in result["text"], change
    assert base.counts() == before


def test_a_second_editor_cannot_silently_overwrite(desk):
    _, _, call = desk
    code = new_item(call)["data"]["id"]
    fields = {"id": code, "question": "คำถาม", "evidence": "[]", "version": 1}
    assert call("studio.save", answer="ของคนแรก", by="ก", **fields)["code"] == "ok"
    assert call("studio.save", answer="ของคนที่สอง", by="ข", **fields)["code"] == "stale"


def test_a_program_draft_needs_a_person_before_approval(desk):
    base, _, call = desk
    code = new_item(call, by="AI-คัดตัวบท")["data"]["id"]
    assert "บันทึก" in call("studio.approve", id=code, version=1, by="ข")["text"]


def test_the_list_is_divided_by_kind_of_welfare_and_each_count_says_what_it_would_show(desk):
    base, _, call = desk
    base.register(SearchEntry("C88-001", "คำถามประเภทที่สองเรื่องรถยนต์ที่ยังไม่มีคำตอบ", ()), "ประเภทที่สอง", 2)
    categories = [dict(call("studio.get")["data"]["categories"]).popitem()[0], "C88"]
    first = new_item(call, category=categories[0], question="คำถามประเภทแรกเรื่องเก้าอี้")["data"]["id"]
    second = "C88-001"
    everything = call("studio.list")["data"]
    assert {first, second} <= {r["faq_id"] for r in everything["rows"]}
    assert everything["category_counts"][categories[0]] >= 1 and everything["category_counts"][categories[1]] >= 1
    only_first = call("studio.list", category=categories[0])["data"]
    assert {r["category_code"] for r in only_first["rows"]} == {categories[0]}
    assert sum(only_first["counts"].values()) == len(only_first["rows"])  # stage chips follow the kind
    assert only_first["category_counts"] == everything["category_counts"]  # the kinds still show their totals
    narrowed = call("studio.list", category=categories[0], stage="question")["data"]
    assert first not in {r["faq_id"] for r in narrowed["rows"]}
    searched = call("studio.list", q="รถยนต์")["data"]
    assert [r["faq_id"] for r in searched["rows"]] == [second]
    assert list(searched["category_counts"]) == [categories[1]]
