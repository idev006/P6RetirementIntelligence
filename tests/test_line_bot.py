"""End to end over real HTTP on localhost with a fake LINE reply. Test credentials only."""

import json
import threading
import urllib.error
import urllib.request
from datetime import date

import pytest

from p6ri.adapters.sqlite_store import Database, SqliteGuests
from p6ri.domain.messages import InboundMessage
from p6ri.adapters.line_api import LineClient, LineConfig
from p6ri.adapters.memory import FixedClock
from p6ri.composition import build_gateway, build_line_bot
from p6ri.gateway.line import signature_of
from p6ri.infrastructure.webhook_server import PATH, create_server
from p6ri.presentation.line import CLOSED, TOO_LONG, render
from p6ri.presentation.view import UNVERIFIED

TESTER = "U" + "0" * 32
CONFIG = LineConfig("test-secret", "test-token", (TESTER,))


@pytest.fixture
def line(tmp_path):
    sent: list[tuple[str, list[str]]] = []
    gateway = build_gateway(clock=FixedClock(date(2026, 12, 8)))
    bot = build_line_bot(tmp_path, gateway, CONFIG, lambda token, texts: sent.append((token, texts)))
    server = create_server(bot.receive, bot.process, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(text, user=TESTER, event_id="e1", signature=None, path=PATH):
        body = json.dumps({"events": [{
            "type": "message", "webhookEventId": event_id, "timestamp": 1, "replyToken": event_id,
            "source": {"type": "user", "userId": user},
            "message": {"type": "text", "text": text}}]}).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}{path}", data=body, method="POST",
            headers={"x-line-signature": signature or signature_of(b"test-secret", body)})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        server.pending.join()
        return status

    yield post, sent
    server.shutdown()
    server.server_close()


def test_tester_gets_an_answer_with_references(line):
    post, sent = line
    assert post("การจองห้องประชุมตัวอย่างทำอย่างไร") == 200
    token, texts = sent[0]
    assert token == "e1" and "อ้างอิง 2:" in "\n".join(m["text"] for m in texts)


def test_unlisted_user_never_reaches_the_engine(line):
    post, sent = line
    post("การจองห้องประชุมตัวอย่างทำอย่างไร", user="U" + "1" * 32)
    assert sent == [("e1", [CLOSED])]


def test_redelivery_is_answered_once(line):
    post, sent = line
    post("สวัสดี")
    post("สวัสดี")
    assert len(sent) == 1


@pytest.mark.parametrize(("kwargs", "status"), [
    ({"signature": "wrong"}, 401), ({"path": "/other"}, 404)])
def test_rejected_requests_send_nothing(line, kwargs, status):
    post, sent = line
    assert post("สวัสดี", **kwargs) == status and sent == []


def result(text="", answers=(), code=""):
    return {"text": text, "code": code, "answers": list(answers)}


def test_long_answers_are_split_without_losing_text():
    answer = {"faq_id": "A", "text": "\n".join(["ก" * 1000] * 10), "references": ["r"],
              "unverified": True}
    messages = render(result(answers=[answer], code="references"))
    assert UNVERIFIED not in render(result(answers=[{**answer, "unverified": False}]))[0]
    assert 1 < len(messages) <= 5 and all(len(m) <= 4500 for m in messages)
    assert messages[0].startswith(UNVERIFIED)
    assert "".join(messages).count("ก") == 10000


def test_oversized_answer_is_not_sent_in_part():
    answer = {"faq_id": "A", "text": "ก" * 30000, "references": ["r"]}
    assert render(result(answers=[answer])) == [TOO_LONG]


def test_reply_request_shape():
    seen = []
    client = LineClient("test-token", lambda *args: seen.append(args) or {})
    client.reply("rt", ["หนึ่ง", "สอง"])
    method, url, headers, body = seen[0]
    assert (method, url) == ("POST", "https://api.line.me/v2/bot/message/reply")
    assert json.loads(body)["messages"][1] == {"type": "text", "text": "สอง"}


def test_an_invitation_code_lets_one_new_person_in_and_is_never_passed_on(tmp_path):
    sent: list = []
    database = Database(tmp_path / "state.db")
    guests = SqliteGuests(database)
    bot = build_line_bot(tmp_path, build_gateway(clock=FixedClock(date(2026, 12, 8))), CONFIG,
                         lambda token, texts: sent.append(texts), database=database)

    def say(text, user, number):
        message = InboundMessage(f"i{number}", bot._webhook.pseudonym(user), 1, False, text, "t")
        bot.process(message)
        return str(sent[-1])

    first, second = "U" + "2" * 32, "U" + "3" * 32
    guests.invite("P6-abc123")
    assert CLOSED in say("สวัสดี", first, 1) and CLOSED in say("P6-WRONG", first, 2)
    assert CLOSED not in say(" p6-ABC123 ", first, 3) and "p6" not in str(sent[-1]).lower()
    assert CLOSED not in say("การจองห้องประชุมตัวอย่างทำอย่างไร", first, 4)
    assert CLOSED in say("P6-ABC123", second, 5)  # used up
    assert guests.count() == 1 and guests.revoke() == 1
    assert CLOSED in say("สวัสดี", first, 6)



def test_when_the_administrator_opens_the_bot_anyone_is_answered(tmp_path):
    from p6ri.presentation.line import LineBot
    opened = {"yes": False}
    bot = LineBot(_Pseudonyms(), None, None, (), open_to_all=lambda: opened["yes"])
    assert bot._admit("someone", "สวัสดี") is None
    opened["yes"] = True  # takes effect on the next message, without a restart
    assert bot._admit("someone", "สวัสดี") == "สวัสดี"


class _Pseudonyms:
    def pseudonym(self, user_id):
        return user_id
