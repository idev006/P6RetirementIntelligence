"""Adding a legal document by staff (SU22). All text is made up."""

import json

import pytest

from p6ri.adapters.document_files import DocumentFiles
from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.composition import build_gateway
from p6ri.domain import documents as rules
from test_knowledge_db import base  # noqa: F401

TEXT = "มาตรา 1 ข้อความสมมติสำหรับทดสอบ ใช้กับตัวอย่างเท่านั้น และไม่ใช่กฎหมายจริงแต่อย่างใด " * 2
TITLE = "ระเบียบสมมติ ฉบับทดสอบ"


@pytest.fixture
def desk(base, tmp_path):  # noqa: F811
    folder = tmp_path / "documents"
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base,
                            documents=DocumentFiles(folder))

    def call(name, role="writer", **payload):
        return gateway.execute(name, {k: str(v) for k, v in payload.items()}, role=role)

    return base, folder, call


def add(call, **over):
    return call("studio.document_add", **({"title": TITLE, "text": TEXT, "by": "ก"} | over))


def test_a_document_is_kept_as_a_file_and_listed_as_not_yet_certified(desk):
    base, folder, call = desk
    reply = add(call, issuer="หน่วยงานสมมติ")
    assert reply["code"] == "ok"
    document_id = reply["data"]["id"]
    assert (folder / f"{document_id}.txt").read_text(encoding="utf-8") == TEXT
    listed = {d["title"]: d["status"] for d in base.document_list()}
    assert listed[TITLE] == "unreviewed"
    assert TITLE in call("studio.get")["data"]["documents"]  # the evidence picker offers it at once


def test_what_cannot_be_a_document_is_refused_and_nothing_is_kept(desk):
    base, folder, call = desk
    before = len(base.document_list())
    bad = {"ชื่อเอกสาร": {"title": ""}, "สั้นเกินไป": {"text": "สั้น"}, "ไม่ใช่ข้อความ": {"text": TEXT + "\x00"},
           "ไม่ใช่ UTF-8": {"text": TEXT + "�"}, "เสียหายจากการคัดลอก": {"text": TEXT + "" * 20},
           "ใหญ่เกิน": {"text": "ก" * 1_000_000}}
    for words, change in bad.items():
        reply = add(call, **change)
        assert reply["kind"] == "error" and words in reply["text"], words
    assert len(base.document_list()) == before and not list(folder.glob("*"))


def test_the_same_title_or_the_same_text_cannot_be_added_twice(desk):
    _, folder, call = desk
    assert add(call)["code"] == "ok"
    assert add(call, text=TEXT + " ต่างกัน")["code"] == "duplicate"  # same title
    assert add(call, title="ชื่ออื่น")["code"] == "duplicate"  # same text
    assert len(list(folder.glob("*.txt"))) == 1


def test_only_signed_in_staff_may_add_and_a_missing_store_is_said(desk, base, tmp_path):  # noqa: F811
    _, _, call = desk
    assert add(call, role="")["code"] == "forbidden" and add(call, role="stranger")["code"] == "forbidden"
    assert add(call, by="")["code"] == "no_name"
    bare = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base)
    assert bare.execute("studio.document_add", {"title": TITLE, "text": TEXT, "by": "ก"}, role="writer")["code"] == "unavailable" \
        or "studio.document_add" not in bare.execute("core.commands")["text"]


def test_an_answer_citing_a_new_document_publishes_only_after_the_head_certifies_it(desk):
    base, _, call = desk
    assert add(call)["code"] == "ok"
    category = dict(call("studio.get")["data"]["categories"]).popitem()[0]
    evidence = [{"document": TITLE, "locator": "มาตรา 1", "quote": "ข้อความสมมติสำหรับทดสอบ"}]
    code = call("studio.save", question="คำถามสมมติเรื่องระเบียบ", category=category, answer="คำตอบสมมติ", by="ก",
                evidence=json.dumps(evidence))["data"]["id"]
    assert call("studio.approve", role="reviewer", id=code, version=1, by="ข")["code"] == "ok"
    assert "ยังไม่ได้รับรอง" in call("studio.publish", role="head", id=code, version=1, by="หัวหน้า")["text"]
    document_id = next(d["id"] for d in base.document_list() if d["title"] == TITLE)
    assert call("studio.certify", role="head", id=document_id, by="หัวหน้า")["code"] == "ok"
    assert call("studio.publish", role="head", id=code, version=1, by="หัวหน้า")["code"] == "ok"


def test_rules_give_the_same_id_to_the_same_text_whatever_the_line_endings():
    assert rules.document_id(rules.clean("ก\r\nข")) == rules.document_id("ก\nข")
    assert rules.problems(TITLE, TEXT) == []
