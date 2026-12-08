"""LINE webhook ingress: verify the raw body, parse, deduplicate, store, acknowledge.

Only text messages from one-to-one chats are accepted. Processing happens after storage.
A storage failure raises, so the channel receives an error and can redeliver.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass

from p6ri.application.ports import Inbox
from p6ri.domain.dialogue import PERSONAL_DATA, REDACTED
from p6ri.domain.messages import InboundMessage
from p6ri.domain.thai_text import normalize

MAX_BODY_BYTES = 256 * 1024  # defensive limit chosen by this project, not a LINE figure


@dataclass(frozen=True)
class WebhookResult:
    status: int  # HTTP status to return
    accepted: tuple[InboundMessage, ...] = ()
    duplicates: int = 0
    ignored: int = 0


def signature_of(secret: bytes, body: bytes) -> str:
    return base64.b64encode(hmac.new(secret, body, hashlib.sha256).digest()).decode("ascii")


class LineWebhook:
    def __init__(self, channel_secret: bytes, pseudonym_key: bytes, inbox: Inbox) -> None:
        if not channel_secret or not pseudonym_key:
            raise ValueError("channel_secret and pseudonym_key are required")
        self._secret = channel_secret
        self._pseudonym_key = pseudonym_key
        self._inbox = inbox
        self._channel_ids: dict[str, str] = {}  # pseudonym -> real id, memory only

    def pseudonym(self, user_id: str) -> str:
        return hmac.new(self._pseudonym_key, user_id.encode("utf-8"), hashlib.sha256).hexdigest()

    def channel_id(self, user_key: str) -> str:
        """The real LINE id of a sender seen since start; asked for only after consent."""
        return self._channel_ids.get(user_key, "")

    def handle(self, body: bytes, signature: str) -> WebhookResult:
        if len(body) > MAX_BODY_BYTES:
            return WebhookResult(413)
        expected = signature_of(self._secret, body).encode("ascii")
        if not hmac.compare_digest(expected, signature.encode("utf-8")):
            return WebhookResult(401)
        try:
            events = json.loads(body.decode("utf-8"))["events"]
        except (UnicodeDecodeError, ValueError, KeyError, TypeError, RecursionError):
            return WebhookResult(400)
        if not isinstance(events, list):
            return WebhookResult(400)

        accepted: list[InboundMessage] = []
        duplicates = ignored = 0
        for event in events:
            message = self._parse(event)
            if message is None:
                ignored += 1
            elif self._inbox.add(message):
                accepted.append(message)
            else:
                duplicates += 1
        return WebhookResult(200, tuple(accepted), duplicates, ignored)

    def _parse(self, event: object) -> InboundMessage | None:
        try:
            if (event["type"], event["message"]["type"], event["source"]["type"]) != (
                    "message", "text", "user"):
                return None
            values = (event["webhookEventId"], event["source"]["userId"],
                      event["message"]["text"], event["replyToken"])
            timestamp = event["timestamp"]
            redelivery = event.get("deliveryContext", {}).get("isRedelivery") is True
        except (KeyError, TypeError, AttributeError):
            return None
        if isinstance(values[1], str):
            self._channel_ids[self.pseudonym(values[1])] = values[1]
        if not all(isinstance(v, str) and v for v in values) or type(timestamp) is not int:
            return None
        event_id, user_id, text, reply_token = values
        if PERSONAL_DATA.search(text) or PERSONAL_DATA.search(normalize(text)):
            text = REDACTED  # before it can be stored
        return InboundMessage(event_id, self.pseudonym(user_id), timestamp, redelivery,
                              text, reply_token)
