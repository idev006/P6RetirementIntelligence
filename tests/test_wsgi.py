"""The bot and the calculator as a WSGI application, for a host that allows no threads. Test credentials only."""

import io
import json
import threading

from p6ri import composition
from p6ri.adapters.line_api import LineClient
from p6ri.gateway.line import signature_of
from p6ri.infrastructure.migrate import upgrade
from p6ri.infrastructure.webhook_server import PATH
from p6ri.infrastructure.wsgi import line_app
from p6ri.intelligence.consensus import ConsensusChooser


def call(app, method, path, body=b"", **extra):
    seen = {}

    def start(status, headers):
        seen.update(status=int(status.split()[0]), headers=dict(headers))

    environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "CONTENT_LENGTH": str(len(body)),
               "wsgi.input": io.BytesIO(body), **extra}
    data = b"".join(app(environ, start))
    return seen["status"], seen["headers"], data


def other(environ, start):
    start("404 Not Found", [])
    return [b"other"]


def test_a_message_is_answered_before_the_request_returns():
    done = []
    app = line_app(lambda body, signature: (200, [body.decode(), signature]), done.append, other)
    assert call(app, "POST", PATH, b"hello", HTTP_X_LINE_SIGNATURE="sig")[0] == 200
    assert done == ["hello", "sig"]


def test_a_failure_asks_the_channel_to_send_again():
    def receive(body, signature):
        raise OSError("disk")

    assert call(line_app(receive, print, other), "POST", PATH, b"x")[0] == 500


def test_pages_audio_ranges_and_the_rest():
    name = "a" * 32 + ".m4a"
    app = line_app(None, None, other, audio=lambda file: b"0123456789" if file == name else None,
                   pages={"/contact": lambda: b"<p>x</p>"})
    assert call(app, "GET", "/health")[0] == 200
    assert call(app, "GET", "/contact")[2] == b"<p>x</p>"
    status, headers, data = call(app, "GET", f"/audio/{name}", HTTP_RANGE="bytes=2-4")
    assert (status, data, headers["Content-Range"]) == (206, b"234", "bytes 2-4/10")
    assert call(app, "GET", f"/audio/{name}")[2] == b"0123456789"
    assert call(app, "GET", "/audio/" + "b" * 32 + ".m4a")[0] == 404
    assert call(app, "GET", "/anything")[2] == b"other"


class Member:
    def __init__(self, answer):
        self.answer, self.thread = answer, None

    def choose(self, question, candidates):
        self.thread = threading.current_thread()
        return self.answer


def test_without_threads_both_models_are_asked_here_and_decide_the_same():
    for first, second in (("A", "A"), ("A", "B")):
        members = Member(first), Member(second)
        alone = ConsensusChooser(*members, parallel=False).choose("q", [])
        assert [m.thread for m in members] == [threading.current_thread()] * 2
        assert alone == ConsensusChooser(Member(first), Member(second)).choose("q", [])


def test_the_whole_application_runs_without_starting_a_thread(tmp_path, monkeypatch):
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "test-secret")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "test-token")
    (tmp_path / composition.KNOWLEDGE_FILE).parent.mkdir(parents=True)
    upgrade(tmp_path / composition.KNOWLEDGE_FILE)
    sent = []
    monkeypatch.setattr(LineClient, "reply", lambda self, token, messages: sent.append(token))

    def refuse(self):
        raise AssertionError("this host allows no threads")

    monkeypatch.setattr(threading.Thread, "start", refuse)
    app = composition.web_app(tmp_path)
    body = json.dumps({"events": [{
        "type": "message", "webhookEventId": "e1", "timestamp": 1, "replyToken": "r1",
        "source": {"type": "user", "userId": "U" + "1" * 32},
        "message": {"type": "text", "text": "สวัสดี"}}]}).encode("utf-8")
    assert call(app, "POST", PATH, body,
                HTTP_X_LINE_SIGNATURE=signature_of(b"test-secret", body))[0] == 200
    assert sent == ["r1"]
    assert call(app, "GET", "/health")[0] == 200
    status, _, data = call(app, "POST", "/api/calculators", b"{}", CONTENT_TYPE="application/json")
    assert status == 200 and json.loads(data)
    assert call(app, "POST", "/api/calculators", b"{}", CONTENT_TYPE="text/plain")[0] == 400
