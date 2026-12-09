"""The JSON side of the staff screen, and that the Vue app's sample data (its stub) is true to it."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.application.engines.studio import EDITOR
from p6ri.composition import build_gateway
from p6ri.presentation import studio
from test_knowledge_db import base  # noqa: F401

CONTRACT = Path(__file__).resolve().parents[1] / "web" / "contract"
DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


def sample(name):
    return json.loads((CONTRACT / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def server(base):  # noqa: F811
    base.add_document("d1", "เอกสารสมมติ", "0" * 64, "none")
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base)
    httpd = studio.create_server(gateway, EDITOR, 0, token="t0k", static=DIST, title="ทดสอบ")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    root = f"http://127.0.0.1:{httpd.server_port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def fetch(path, body=None, headers=None):
        request = urllib.request.Request(
            root + path, json.dumps(body).encode() if body is not None else None,
            {"Cookie": "who=%E0%B8%81", "Content-Type": "application/json"} | (headers or {}))
        try:
            with opener.open(request, timeout=5) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read(), error.headers

    def api(path, body=None, token="t0k"):
        status, data, headers = fetch(path, body, {"X-Token": token})
        return status, json.loads(data), headers

    yield api, fetch, base
    httpd.shutdown()
    httpd.server_close()


def keys(value):
    return set(value)


def test_the_samples_the_app_is_built_on_have_the_shape_of_the_real_api(server):
    api, _, base = server
    meta = api("/api/meta")[1]
    assert keys(meta) == keys(sample("meta")) and meta["title"] == "ทดสอบ"
    assert set(meta["stages"]) >= set(sample("meta")["stages"])

    code = api("/api/save", {"category": next(iter(dict(meta["categories"]))), "question": "ยืมเก้าอี้ได้กี่วัน",
                             "answer": "ยืมได้ 7 วัน", "key": "ยืมได้ 7 วัน", "priority": "1",
                             "evidence": [{"document": "เอกสารสมมติ", "locator": "ข้อ 1", "quote": "ยืมได้ 7 วัน"}]})[1]["data"]["id"]
    listing = api("/api/list")[1]
    assert keys(sample("list")) <= keys(listing) and keys(listing["data"]) == keys(sample("list")["data"])
    assert keys(listing["data"]["rows"][0]) == keys(sample("list")["data"]["rows"][0])
    faq = api(f"/api/faq?id={code}")[1]
    assert keys(sample("faq")) <= keys(faq) and keys(faq["data"]) == keys(sample("faq")["data"])
    assert keys(faq["data"]["item"]) == keys(sample("faq")["data"]["item"])
    assert keys(faq["data"]["item"]["evidence"][0]) == keys(sample("faq")["data"]["item"]["evidence"][0])
    documents = api("/api/documents")[1]
    assert keys(sample("documents")) <= keys(documents)
    assert keys(documents["data"]["documents"][0]) == keys(sample("documents")["data"]["documents"][0])


def test_the_app_writes_through_the_same_rules(server):
    api, _, base = server
    form = {"category": next(iter(dict(api("/api/meta")[1]["categories"]))), "question": "ยืมเก้าอี้ได้กี่วัน", "answer": "ยืมได้ 7 วัน"}
    status, saved, _ = api("/api/save", form)
    code = saved["data"]["id"]
    assert saved["code"] == "ok" and base.current(code, preview=True).answer == "ยืมได้ 7 วัน"
    # the same writer cannot approve; a similar new question is stopped until confirmed
    assert "คนละคน" in api("/api/approve", {"id": code, "version": 1})[1]["text"]
    similar = api("/api/save", form)[1]
    assert similar["code"] == "similar" and similar["data"]["similar"][0]["faq_id"] == code
    assert api("/api/save", form | {"confirm": True})[1]["code"] == "ok"


def test_a_wrong_token_or_host_changes_nothing(server):
    api, fetch, base = server
    before = base.counts()
    assert api("/api/save", {"question": "x"}, token="wrong")[0] == 403
    assert fetch("/api/meta", headers={"Host": "evil.example"})[0] == 403
    assert fetch("/api/save", {"question": "x"}, headers={"Host": "evil.example", "X-Token": "t0k"})[0] == 403
    assert base.counts() == before


def test_the_built_app_is_served_with_a_strict_policy_and_nothing_outside_it(server):
    _, fetch, _ = server
    if not (DIST / "index.html").is_file():
        pytest.skip("web/dist is not built")
    status, body, headers = fetch("/app/")
    assert status == 200 and b'id="app"' in body
    assert "script-src 'self'" in headers["Content-Security-Policy"]
    asset = next((DIST / "assets").glob("*.js")).name
    assert fetch(f"/app/assets/{asset}")[2]["Content-Type"].startswith("text/javascript")
    assert fetch("/app/assets/..%2f..%2fpackage.json")[0] == 404
    assert fetch("/app/%2e%2e/%2e%2e/src/p6ri/composition.py")[0] in (200, 404)
    assert b"def serve_studio" not in fetch("/app/%2e%2e/%2e%2e/src/p6ri/composition.py")[1]
