"""LINE UI: one of the shells over the gateway. Formats for LINE; no business rules.

Only listed testers and invited people reach the engine, unless the administrator has opened the bot to all.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable

from p6ri.gateway.api import Gateway
from p6ri.gateway.line import LineWebhook
from p6ri.presentation.line_card import card
from p6ri.presentation.view import (blocks, choices, components, is_released,
                                    is_test_draft, listening_text)

log = logging.getLogger(__name__)

MAX_MESSAGES = 5  # per reply, from the Messaging API reference
CHUNK = 4500  # kept below the per-message text limit
MAX_BUTTONS = 13  # quick reply items per message
MAX_LABEL = 20  # button label length
CLOSED = "ระบบอยู่ระหว่างทดสอบภายใน ยังไม่เปิดให้ใช้งาน"
TOO_LONG = "คำตอบยาวเกินกว่าจะส่งครบทางแชต จึงไม่ส่งเพียงบางส่วน กรุณาติดต่อเจ้าหน้าที่"


def render(result: dict) -> list[str]:
    """Exact approved text with all references, split at line ends, never truncated."""
    messages: list[str] = []
    for line in "\n\n".join(blocks(result)).split("\n"):
        for piece in (line[i:i + CHUNK] for i in range(0, max(len(line), 1), CHUNK)):
            if messages and len(messages[-1]) + len(piece) + 1 <= CHUNK:
                messages[-1] += "\n" + piece
            else:
                messages.append(piece)
    messages = [m.strip("\n") for m in messages if m.strip()]
    return messages if len(messages) <= MAX_MESSAGES else [TOO_LONG]


def quick_reply(buttons: Iterable[tuple[str, str]]) -> dict | None:
    """Buttons show on phones only, so the message text always names the choices too."""
    items = [{"type": "action", "action": {"type": "message", "label": label[:MAX_LABEL],
                                           "text": value}}
             for label, value in list(buttons)[:MAX_BUTTONS]]
    return {"items": items} if items else None


def messages(result: dict, theme: dict | None = None) -> list[dict]:
    if theme and theme.get("layout") == "card":
        flex = card(components(result), theme)
        if flex:
            return [flex]
    built = [{"type": "text", "text": text} for text in render(result)]
    buttons = quick_reply(choices(result))
    if buttons and built:
        built[-1]["quickReply"] = buttons
    return built


def with_audio(built: list[dict], base_url: str, clip: dict) -> list[dict]:
    """Audio first, then the same text; the last message keeps the buttons plus mute."""
    if len(built) >= MAX_MESSAGES or not built:
        return built  # never drop text to make room for sound
    audio = {"type": "audio", "originalContentUrl": f"{base_url}/audio/{clip['file']}",
             "duration": int(clip["duration_ms"])}
    last = dict(built[-1])
    items = list(last.get("quickReply", {}).get("items", []))
    if len(items) < MAX_BUTTONS:
        last["quickReply"] = {"items": items + quick_reply([("ปิดเสียง", "ปิดเสียง")])["items"]}
    return [audio, *built[:-1], last]


class LineBot:
    def __init__(self, webhook: LineWebhook, gateway: Gateway,
                 reply: Callable[[str, list[str]], None], tester_ids: Iterable[str],
                 inbox=None, outbox=None, audio_url: str = "", identities=None,
                 guests=None, open_to_all: Callable[[], bool] = lambda: False) -> None:
        self._open_to_all = open_to_all  # asked for every message, so a change takes effect at once
        self._webhook = webhook
        self._gateway = gateway
        self._reply = reply
        self._identities = identities  # real LINE ids, only for users who agreed
        self._audio_url = audio_url.rstrip("/")  # public HTTPS address of this server
        self._inbox = inbox  # durable stores; None keeps everything in memory
        self._outbox = outbox
        self._testers = {webhook.pseudonym(user_id) for user_id in tester_ids}
        self._guests = guests  # people let in by an invitation code

    def receive(self, body: bytes, signature: str):
        """Fast path: verify and store. Returns (HTTP status, messages to process)."""
        result = self._webhook.handle(body, signature)
        log.info("webhook status=%s new=%s duplicate=%s ignored=%s", result.status,
                 len(result.accepted), result.duplicates, result.ignored)
        return result.status, result.accepted

    def _add_audio(self, result: dict, built: list[dict]) -> list[dict]:
        wanted = listening_text(result)
        if not wanted or not self._audio_url.startswith("https://"):
            return built
        payload = {"text": wanted, "test_draft": "yes" if is_test_draft(result) else "",
                   "released": "yes" if is_released(result) else ""}
        clip = self._gateway.execute("voice.find", payload,
                                     request_id=result["request_id"])
        if clip["code"] != "audio":
            return built
        return with_audio(built, self._audio_url, clip["data"])

    def _add_contact_page(self, result: dict, built: list[dict]) -> list[dict]:
        """Asked how to reach the staff: the address of the contact page goes with the reply."""
        if (result["code"] != "handoff" or not self._audio_url.startswith("https://")
                or len(built) >= MAX_MESSAGES):
            return built
        link = {"type": "text", "text": f"ดูช่องทางติดต่อเจ้าหน้าที่ได้ที่\n{self._audio_url}/contact"}
        if built and "quickReply" in built[-1]:  # buttons show only under the last message
            link["quickReply"] = built[-1]["quickReply"]
            built = [*built[:-1], {k: v for k, v in built[-1].items() if k != "quickReply"}]
        return [*built, link]

    def _apply_consent(self, user_key: str, answer: str | None) -> None:
        if not self._identities or not answer:
            return
        if answer == "yes" and self._webhook.channel_id(user_key):
            self._identities.consent(user_key, self._webhook.channel_id(user_key))
        elif answer == "no":
            self._identities.withdraw(user_key)

    def _admit(self, user_key: str, text: str) -> str | None:
        """The text to answer, or None for someone not let in. A code is never passed on."""
        if user_key in self._testers:
            return text
        if self._guests is not None:
            if self._guests.admitted(user_key):
                return text
            if self._guests.redeem(text, user_key):  # even when open: a code is never passed on
                log.info("a new user was let in by an invitation code")
                return "สวัสดี"
        return text if self._open_to_all() else None

    def process(self, message) -> None:
        """Handle each event once: the outbox is claimed before anything is sent."""
        if self._outbox and not self._outbox.begin(message.event_id):
            return
        delivered = False
        try:
            text = self._admit(message.user_key, message.text)
            if text is not None:
                result = self._gateway.chat(message.user_key, text,
                                            request_id=message.event_id)
                texts = messages(result, self._gateway.theme())
                texts = self._add_audio(result, texts)
                texts = self._add_contact_page(result, texts)
                self._apply_consent(message.user_key, result["data"].get("consent"))
                log.info("answered request=%s kind=%s code=%s", result["request_id"],
                         result["kind"], result["code"])
            else:
                texts = [CLOSED]
                log.info("message from an unlisted user")
            self._reply(message.reply_token, texts)
            delivered = True
        except Exception as exc:  # keep serving; never log message text or tokens
            log.error("processing failed: %s %s", type(exc).__name__, getattr(exc, "code", ""))
        finally:
            if self._outbox:
                self._outbox.end(message.event_id, delivered)
            if self._inbox:
                self._inbox.finish(message.event_id)
