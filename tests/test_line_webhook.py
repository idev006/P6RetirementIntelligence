"""Mock LINE events only. Keys below are test values, not real credentials."""

import base64
import json

import pytest

from p6ri.adapters.memory import InMemoryInbox
from p6ri.gateway.line import MAX_BODY_BYTES, LineWebhook, signature_of

SECRET = b"test-channel-secret"


def event(event_id="01TEST", **overrides):
    return {
        "type": "message", "webhookEventId": event_id, "timestamp": 1000, "replyToken": "rt",
        "source": {"type": "user", "userId": "U-test-user"},
        "message": {"type": "text", "text": "บำนาญคืออะไร"},
        "deliveryContext": {"isRedelivery": False},
        **overrides,
    }


def body_of(*events):
    return json.dumps({"events": list(events)}, ensure_ascii=False).encode("utf-8")


@pytest.fixture
def inbox():
    return InMemoryInbox()


@pytest.fixture
def webhook(inbox):
    return LineWebhook(SECRET, b"test-pseudonym-key", inbox)


def send(webhook, body):
    return webhook.handle(body, signature_of(SECRET, body))


def test_signature_matches_rfc4231_vector():
    # RFC 4231 test case 2, so the check is not only against our own function.
    expected = bytes.fromhex("5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843")
    assert signature_of(b"Jefe", b"what do ya want for nothing?") == base64.b64encode(expected).decode()


def test_valid_event_is_stored(webhook, inbox):
    result = send(webhook, body_of(event()))
    assert (result.status, len(result.accepted)) == (200, 1)
    assert inbox.messages["01TEST"].text == "บำนาญคืออะไร"


@pytest.mark.parametrize("signature", ["", "wrong", "ลายเซ็น"])
def test_invalid_signature_stores_nothing(webhook, inbox, signature):
    assert webhook.handle(body_of(event()), signature).status == 401
    assert inbox.messages == {}


def test_signature_covers_raw_bytes(webhook):
    body = body_of(event())
    assert webhook.handle(body + b" ", signature_of(SECRET, body)).status == 401


def test_redelivery_is_deduplicated(webhook):
    send(webhook, body_of(event()))
    again = send(webhook, body_of(event(deliveryContext={"isRedelivery": True})))
    assert (again.status, again.accepted, again.duplicates) == (200, (), 1)


def test_duplicate_inside_one_batch(webhook):
    assert send(webhook, body_of(event(), event())).duplicates == 1


def test_user_id_is_pseudonymised_and_secrets_stay_out_of_repr(webhook):
    message = send(webhook, body_of(event())).accepted[0]
    shown = repr(message)
    assert "U-test-user" not in shown and "บำนาญ" not in shown and "rt" != message.user_key
    assert "reply_token" not in shown
    assert message.user_key != "U-test-user" and len(message.user_key) == 64


@pytest.mark.parametrize("bad", [
    event(type="follow"),
    event(message={"type": "sticker"}),
    event(source={"type": "group", "groupId": "G", "userId": "U"}),
    event(webhookEventId=""),
    event(timestamp="soon"),
    event(deliveryContext="x"),
    "not-an-object",
])
def test_unsupported_or_malformed_event_is_ignored(webhook, bad):
    result = send(webhook, body_of(bad))
    assert (result.status, result.accepted, result.ignored) == (200, (), 1)


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"events": 1}', b"\xff", b"{}"])
def test_malformed_body(webhook, body):
    assert send(webhook, body).status == 400


def test_verification_ping_with_no_events(webhook):
    assert send(webhook, body_of()).status == 200


def test_oversized_body(webhook):
    assert send(webhook, b"x" * (MAX_BODY_BYTES + 1)).status == 413


def test_storage_failure_is_not_acknowledged(webhook, inbox, monkeypatch):
    def fail(message):
        raise OSError("disk")

    monkeypatch.setattr(inbox, "add", fail)
    with pytest.raises(OSError):
        send(webhook, body_of(event()))


def test_empty_secret_is_refused(inbox):
    with pytest.raises(ValueError):
        LineWebhook(b"", b"k", inbox)
