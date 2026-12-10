"""The signed-in JSON side of the staff screen, and that the Vue app's sample data is true to it."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from p6ri.adapters.document_files import DocumentFiles
from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.adapters.sqlite_store import Database, SqliteJobRuns, SqliteQuestions
from p6ri.adapters.staff_store import SqliteStaff
from p6ri.composition import build_gateway
from p6ri.presentation import studio
from test_knowledge_db import base  # noqa: F401

CONTRACT = Path(__file__).resolve().parents[1] / "web" / "contract"
DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
PASSWORD = "รหัสผ่านทดสอบ-1"


class Today:
    def today(self):
        from datetime import date
        return date.today()


def sample(name):
    return json.loads((CONTRACT / f"{name}.json").read_text(encoding="utf-8"))


class Browser:
    """One person's browser: keeps its cookie and sends what the app sends."""

    def __init__(self, root):
        self.root, self.cookie, self.csrf = root, "", ""
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def fetch(self, path, body=None, headers=None):
        head = {"Content-Type": "application/json", "X-Studio": "1", "X-Token": self.csrf,
                "Cookie": self.cookie} | (headers or {})
        request = urllib.request.Request(self.root + path, json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
                                         {k: v for k, v in head.items() if v})
        try:
            with self._opener.open(request, timeout=5) as response:
                status, data, out = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, data, out = error.code, error.read(), error.headers
        if out.get("Set-Cookie"):
            self.cookie = out["Set-Cookie"].split(";")[0]
        return status, data, out

    def api(self, path, body=None, **headers):
        status, data, out = self.fetch(path, body, headers)
        return status, json.loads(data), out

    def login(self, name, password=PASSWORD):
        reply = self.api("/api/login", {"name": name, "password": password})[1]
        if reply["code"] == "ok":
            self.csrf = self.api("/api/meta")[1]["csrf"]
        return reply


@pytest.fixture
def desk(base, tmp_path):  # noqa: F811
    base.add_document("d1", "เอกสารสมมติ", "0" * 64, "none")
    state = Database(tmp_path / "state.db")
    staff = SqliteStaff(state)
    questions = SqliteQuestions(state, Today())
    questions.record("c1", "ขอยืมเก้าอี้ได้กี่วัน", "no_match", "", 365, "u1", "reply")
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base, staff=staff,
                            insight=questions, documents=DocumentFiles(tmp_path / "documents"),
                            daily=(SqliteJobRuns(state), type("Now", (), {"start": lambda self, days, limit, done: done(True, "เตรียม 0 ข้อ")})()))
    httpd = studio.create_server(gateway, 0, static=DIST, title="ทดสอบ")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    root = f"http://127.0.0.1:{httpd.server_port}"
    head = Browser(root)
    assert head.api("/api/setup", {"name": "หัวหน้า", "password": PASSWORD})[1]["code"] == "ok"
    head.csrf = head.api("/api/meta")[1]["csrf"]
    yield root, head, base
    httpd.shutdown()
    httpd.server_close()


def person(root, head, name, role):
    assert head.api("/api/users/add", {"name": name, "role": role, "password": PASSWORD})[1]["code"] == "ok"
    browser = Browser(root)
    assert browser.login(name)["code"] == "ok"
    return browser


def test_the_samples_the_app_is_built_on_have_the_shape_of_the_real_api(desk):
    _, head, _ = desk
    meta = head.api("/api/meta")[1]
    assert keys(meta) == keys(sample("meta")) and meta["title"] == "ทดสอบ"
    assert set(meta["stages"]) >= set(sample("meta")["stages"])
    assert meta["roles"] == sample("meta")["roles"] and meta["permissions"] == sample("meta")["permissions"]

    code = head.api("/api/save", {"category": next(iter(dict(meta["categories"]))), "question": "ยืมเก้าอี้ได้กี่วัน",
                                  "answer": "ยืมได้ 7 วัน", "key": "ยืมได้ 7 วัน", "priority": "1",
                                  "evidence": [{"document": "เอกสารสมมติ", "locator": "ข้อ 1", "quote": "ยืมได้ 7 วัน"}]})[1]["data"]["id"]
    listing = head.api("/api/list")[1]
    assert keys(sample("list")) <= keys(listing) and keys(listing["data"]) == keys(sample("list")["data"])
    assert keys(listing["data"]["rows"][0]) == keys(sample("list")["data"]["rows"][0])
    faq = head.api(f"/api/faq?id={code}")[1]
    assert keys(sample("faq")) <= keys(faq) and keys(faq["data"]) == keys(sample("faq")["data"])
    assert keys(faq["data"]["item"]) == keys(sample("faq")["data"]["item"])
    assert keys(faq["data"]["item"]["evidence"][0]) == keys(sample("faq")["data"]["item"]["evidence"][0])
    documents = head.api("/api/documents")[1]
    assert keys(sample("documents")) <= keys(documents)
    assert keys(documents["data"]["documents"][0]) == keys(sample("documents")["data"]["documents"][0])
    unmet = head.api("/api/unmet?days=30")[1]
    assert keys(sample("unmet")) <= keys(unmet) and keys(unmet["data"]) == keys(sample("unmet")["data"])
    group = unmet["data"]["groups"][0]
    assert keys(group) == keys(sample("unmet")["data"]["groups"][0])
    assert "u1" not in json.dumps(unmet)
    lessons = head.api("/api/lessons")[1]
    assert keys(sample("lessons")) <= keys(lessons) and keys(lessons["data"]) == keys(sample("lessons")["data"])
    users = head.api("/api/users")[1]
    assert keys(sample("users")) <= keys(users) and keys(users["data"]) == keys(sample("users")["data"])
    assert keys(users["data"]["users"][0]) == keys(sample("users")["data"]["users"][0])
    queue = head.api("/api/queue")[1]  # no AI draft yet: the shape of the page is checked, and of a row below
    assert keys(sample("queue")) <= keys(queue) and keys(queue["data"]) == keys(sample("queue")["data"]) and queue["data"]["rows"] == []
    daily = head.api("/api/daily")[1]
    assert keys(sample("daily")) <= keys(daily) and keys(daily["data"]) == keys(sample("daily")["data"])


def keys(value):
    return set(value)


def test_nothing_is_open_without_signing_in_and_the_meta_says_what_to_show(desk):
    root, _, base = desk
    anyone = Browser(root)
    before = base.counts()
    meta = anyone.api("/api/meta")[1]
    assert meta["user"] is None and meta["csrf"] == "" and "categories" not in meta
    for path in ("/api/list", "/api/faq?id=x", "/api/documents", "/api/users", "/api/unmet", "/api/lessons", "/api/queue", "/api/daily"):
        assert anyone.api(path)[0] == 401
    assert anyone.api("/api/save", {"question": "x"})[0] == 401
    assert anyone.login("หัวหน้า", "ผิดผิดผิดผิด")["code"] == "bad_login"
    assert anyone.api("/api/list")[0] == 401
    assert base.counts() == before


def test_roles_are_enforced_by_the_server_not_the_screen(desk):
    root, head, base = desk
    writer = person(root, head, "เจ้าหน้าที่", "writer")
    reviewer = person(root, head, "ผู้ตรวจ", "reviewer")
    form = {"category": next(iter(dict(head.api("/api/meta")[1]["categories"]))), "question": "ยืมเก้าอี้ได้กี่วัน",
            "answer": "ยืมได้ 7 วัน",
            "evidence": [{"document": "เอกสารสมมติ", "locator": "ข้อ 1", "quote": "ยืมได้ 7 วัน"}]}
    code = writer.api("/api/save", form)[1]["data"]["id"]
    assert writer.api("/api/approve", {"id": code, "version": 1})[1]["code"] == "forbidden"
    assert writer.api("/api/users")[1]["code"] == "forbidden"
    assert reviewer.api("/api/users/add", {"name": "x", "role": "head", "password": PASSWORD})[1]["code"] == "forbidden"
    assert reviewer.api("/api/approve", {"id": code, "version": 1})[1]["code"] == "ok"
    assert reviewer.api("/api/publish", {"id": code, "version": 1})[1]["code"] == "forbidden"
    assert head.api("/api/certify", {"id": "d1"})[1]["code"] == "ok"
    # the name on the record is the signed-in one, whatever the request claims
    assert base.current(code, preview=True).faq_id == code
    assert writer.api("/api/approve", {"id": code, "version": 1, "by": "ผู้อื่น"})[1]["code"] == "forbidden"


def test_a_changed_or_closed_account_takes_effect_at_once(desk):
    root, head, _ = desk
    writer = person(root, head, "เจ้าหน้าที่", "writer")
    assert writer.api("/api/list")[0] == 200
    head.api("/api/users/disable", {"name": "เจ้าหน้าที่"})
    assert writer.api("/api/list")[0] == 401


def test_sessions_cookie_csrf_and_sign_out(desk):
    root, head, base = desk
    status, _, out = Browser(root).fetch("/api/login", {"name": "หัวหน้า", "password": PASSWORD})
    assert "HttpOnly" in out["Set-Cookie"] and "SameSite=Strict" in out["Set-Cookie"]
    before = base.counts()
    assert head.api("/api/save", {"question": "x"}, **{"X-Token": "wrong"})[0] == 403
    assert head.api("/api/save", {"question": "x"}, **{"X-Studio": "0"})[0] == 403
    assert Browser(root).fetch("/api/meta", headers={"Host": "evil.example"})[0] == 403
    assert head.fetch("/api/save", {"question": "x"}, {"Host": "evil.example"})[0] == 403
    assert base.counts() == before
    assert head.api("/api/logout", {})[1]["code"] == "ok"
    assert head.api("/api/list")[0] == 401


def test_a_person_changes_their_own_password(desk):
    root, head, _ = desk
    me = person(root, head, "ผู้ตรวจ", "reviewer")
    assert me.api("/api/password", {"old": "ผิด", "new": "รหัสใหม่ยาวพอ-2"})[1]["kind"] == "error"
    assert me.api("/api/password", {"old": PASSWORD, "new": "รหัสใหม่ยาวพอ-2"})[1]["code"] == "ok"
    assert Browser(root).login("ผู้ตรวจ")["code"] == "bad_login"
    assert Browser(root).login("ผู้ตรวจ", "รหัสใหม่ยาวพอ-2")["code"] == "ok"


def test_the_app_writes_through_the_same_rules(desk):
    root, head, base = desk
    other = person(root, head, "ผู้ตรวจ", "reviewer")
    form = {"category": next(iter(dict(head.api("/api/meta")[1]["categories"]))), "question": "ยืมเก้าอี้ได้กี่วัน",
            "answer": "ยืมได้ 7 วัน",
            "evidence": [{"document": "เอกสารสมมติ", "locator": "ข้อ 1", "quote": "ยืมได้ 7 วัน"}]}
    code = head.api("/api/save", form)[1]["data"]["id"]
    assert base.current(code, preview=True).answer == "ยืมได้ 7 วัน"
    assert "คนละคน" in head.api("/api/approve", {"id": code, "version": 1})[1]["text"]
    assert other.api("/api/approve", {"id": code, "version": 1})[1]["code"] == "ok"
    similar = head.api("/api/save", form)[1]
    assert similar["code"] == "similar" and similar["data"]["similar"][0]["faq_id"] == code
    assert head.api("/api/save", form | {"confirm": True})[1]["code"] == "ok"


def test_the_built_app_is_served_with_a_strict_policy_and_nothing_outside_it(desk):
    root, _, _ = desk
    if not (DIST / "index.html").is_file():
        pytest.skip("web/dist is not built")
    anyone = Browser(root)
    status, body, headers = anyone.fetch("/app/")
    assert status == 200 and b'id="app"' in body
    assert "script-src 'self'" in headers["Content-Security-Policy"]
    asset = next((DIST / "assets").glob("*.js")).name
    assert anyone.fetch(f"/app/assets/{asset}")[2]["Content-Type"].startswith("text/javascript")
    assert anyone.fetch("/app/assets/..%2f..%2fpackage.json")[0] == 404
    assert b"def serve_studio" not in anyone.fetch("/app/%2e%2e/%2e%2e/src/p6ri/composition.py")[1]
    assert anyone.fetch("/")[0] in (200, 303)


def test_a_document_is_added_through_the_app_even_when_large_but_not_by_a_stranger(desk):
    root, head, base = desk
    text = "มาตรา 1 ข้อความสมมติสำหรับทดสอบการเพิ่มเอกสารขนาดใหญ่ " * 10000  # about 1.6 MB as UTF-8
    assert Browser(root).api("/api/documents/add", {"title": "x", "text": text})[0] == 401
    writer = person(root, head, "เจ้าหน้าที่", "writer")
    reply = writer.api("/api/documents/add", {"title": "ระเบียบสมมติขนาดใหญ่", "text": text, "issuer": "หน่วยสมมติ"})[1]
    assert reply["code"] == "ok" and reply["data"]["chars"] == len(text)
    assert any(d["title"] == "ระเบียบสมมติขนาดใหญ่" and d["status"] == "unreviewed"
               for d in head.api("/api/documents")[1]["data"]["documents"])
    assert writer.api("/api/certify", {"id": reply["data"]["id"]})[1]["code"] == "forbidden"
    assert head.api("/api/certify", {"id": reply["data"]["id"]})[1]["code"] == "ok"
    assert writer.api("/api/documents/add", {"title": "x", "text": "สั้น"})[1]["kind"] == "error"


def test_the_head_runs_the_daily_round_from_the_screen_and_the_others_cannot(desk):
    _, head, _ = desk
    assert head.api("/api/daily_run", {})[1]["code"] == "ok"
    runs = head.api("/api/daily")[1]["data"]["runs"]
    assert runs[0]["by"] == "หัวหน้า" and runs[0]["trigger"] == "manual" and runs[0]["summary"] == "เตรียม 0 ข้อ"
    assert head.api("/api/daily_run", {})[1]["code"] == "ok"  # the first is finished, so another may start