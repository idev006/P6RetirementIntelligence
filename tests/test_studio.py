"""The staff's FAQ screen: the engine's rules and the web page. All content is made up."""

import json
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.application.engines.studio import EDITOR
from p6ri.composition import build_gateway
from p6ri.presentation import studio
from test_knowledge_db import base  # noqa: F401

ANSWER = "ยืมเก้าอี้ได้ครั้งละ 7 วัน และต้องคืนที่ห้องพัสดุสมมติ"
EVIDENCE = [{"document": "เอกสารสมมติ", "locator": "ข้อ 1", "quote": "ยืมได้ครั้งละ 7 วัน"}]


@pytest.fixture
def desk(base):  # noqa: F811
    base.add_document("d1", "เอกสารสมมติ", "0" * 64, "none")
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base)

    def call(name, role=EDITOR, **payload):
        return gateway.execute(name, {k: str(v) for k, v in payload.items()}, role=role)

    return base, gateway, call


def new_item(call, **over):
    code = dict(call("studio.get")["data"]["categories"]).popitem()[0]
    fields = {"question": "ยืมเก้าอี้สมมติได้กี่วัน", "category": code, "answer": ANSWER, "by": "ก",
              "evidence": json.dumps(EVIDENCE), "phrasings": "ยืมเก้าอี้\nขอยืมเก้าอี้"} | over
    return call("studio.save", **fields)


def test_only_the_studio_may_manage_content(desk):
    _, _, call = desk
    assert call("studio.list", role="")["code"] == "forbidden"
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


# ----- the web page -----

@pytest.fixture
def web(desk):
    base, gateway, call = desk
    server = studio.create_server(gateway, EDITOR, 0, token="t0k")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = f"http://127.0.0.1:{server.server_port}"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)

    def fetch(path, form=None, headers=None):
        request = urllib.request.Request(
            root + path, urllib.parse.urlencode(form, doseq=True).encode() if form else None,
            {"Cookie": "who=" + urllib.parse.quote("ก")} | (headers or {}))
        try:
            with opener.open(request, timeout=5) as response:
                return response.status, response.read().decode(), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode(), error.headers

    yield base, call, fetch
    server.shutdown()
    server.server_close()


def test_pages_show_content_as_text_never_as_markup(web):
    _, call, fetch = web
    code = new_item(call, question="<script>alert(1)</script>", answer="</textarea><b>x</b>",
                    evidence="[]")["data"]["id"]
    for path in ("/", f"/faq?id={code}"):
        status, body, _ = fetch(path)
        assert status == 200 and "<script>alert(1)" not in body and "</textarea><b>" not in body
    assert fetch("/new")[0] == fetch("/documents")[0] == 200
    assert "ท่านชื่ออะไร" in fetch("/", headers={"Cookie": ""})[1]


def test_other_sites_cannot_post_or_borrow_the_address(web):
    base, _, fetch = web
    before = base.counts()
    status, _, headers = fetch("/save", {"question": "x", "token": "wrong"})
    assert status == 303 and headers["Location"] == "/"
    assert fetch("/", headers={"Host": "evil.example"})[0] == 403
    assert base.counts() == before


def test_saving_from_the_form_warns_of_a_similar_question_then_saves(web):
    base, call, fetch = web
    code = new_item(call)["data"]["id"]
    category = code.rsplit("-", 1)[0]
    form = {"token": "t0k", "category": category, "question": "ยืมเก้าอี้สมมติได้กี่วัน",
            "answer": "อีกคำตอบ", "document": ["", ""], "locator": ["", ""], "quote": ["", ""]}
    status, body, _ = fetch("/save", form)
    assert status == 200 and "คล้ายกัน" in body and "อีกคำตอบ" in body
    status, _, headers = fetch("/save", form | {"confirm": "1"})
    assert status == 303 and headers["Location"].endswith("-902")
