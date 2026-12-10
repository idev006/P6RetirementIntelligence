"""LINE Messaging API client and its configuration. Secrets are never printed or logged."""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from p6ri.adapters.settings import load_settings, require

API = "https://api.line.me/v2/bot"
DATA_API = "https://api-data.line.me/v2/bot"  # where files are sent


@dataclass(frozen=True)
class LineConfig:
    channel_secret: str = field(repr=False)
    access_token: str = field(repr=False)
    tester_ids: tuple[str, ...] = field(default=(), repr=False)


def load_line_config(root: Path, environ: Mapping[str, str] = os.environ) -> LineConfig:
    settings = load_settings(root, environ)
    testers = tuple(t.strip() for t in settings.get("LINE_TESTER_IDS", "").split(",") if t.strip())
    return LineConfig(require(settings, "LINE_CHANNEL_SECRET"),
                      require(settings, "LINE_CHANNEL_ACCESS_TOKEN"), testers)


def _send(method: str, url: str, headers: dict, body: bytes | None) -> dict:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read() or b"{}")


class LineClient:
    def __init__(self, access_token: str, transport: Callable[..., dict] = _send) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}",
                         "Content-Type": "application/json"}
        self._transport = transport

    def reply(self, reply_token: str, messages: list[str | dict]) -> None:
        """One attempt: a reply token is single use and a blind resend could duplicate."""
        body = {"replyToken": reply_token, "messages": self._objects(messages)}
        self._transport("POST", f"{API}/message/reply", self._headers,
                        json.dumps(body, ensure_ascii=False).encode("utf-8"))

    def validate(self, messages: list[str | dict]) -> None:
        """Let LINE check message objects without sending anything."""
        body = {"messages": self._objects(messages)}
        self._transport("POST", f"{API}/message/validate/reply", self._headers,
                        json.dumps(body, ensure_ascii=False).encode("utf-8"))

    @staticmethod
    def _objects(messages: list[str | dict]) -> list[dict]:
        return [{"type": "text", "text": m} if isinstance(m, str) else m for m in messages]

    def bot_info(self) -> dict:
        return self._transport("GET", f"{API}/info", self._headers, None)

    def rich_menus(self) -> list[dict]:
        return self._transport("GET", f"{API}/richmenu/list", self._headers, None).get("richmenus", [])

    def create_rich_menu(self, menu: dict) -> str:
        return self._transport("POST", f"{API}/richmenu", self._headers,
                               json.dumps(menu, ensure_ascii=False).encode("utf-8"))["richMenuId"]

    def upload_rich_menu_image(self, menu_id: str, image: bytes, content_type: str = "image/jpeg") -> None:
        self._transport("POST", f"{DATA_API}/richmenu/{menu_id}/content",
                        {**self._headers, "Content-Type": content_type}, image)

    def show_rich_menu_to_everyone(self, menu_id: str) -> None:
        self._transport("POST", f"{API}/user/all/richmenu/{menu_id}", self._headers, b"")

    def delete_rich_menu(self, menu_id: str) -> None:
        self._transport("DELETE", f"{API}/richmenu/{menu_id}", self._headers, None)

    def webhook_endpoint(self) -> dict:
        return self._transport("GET", f"{API}/channel/webhook/endpoint", self._headers, None)

    def set_webhook(self, url: str) -> None:
        self._transport("PUT", f"{API}/channel/webhook/endpoint", self._headers,
                        json.dumps({"endpoint": url}).encode("utf-8"))

    def test_webhook(self) -> dict:
        """Ask LINE to call the registered endpoint with an empty, signed event list."""
        return self._transport("POST", f"{API}/channel/webhook/test", self._headers, b"{}")
