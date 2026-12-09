"""The data side of the staff screen: JSON for the Vue app and the app's own static files.

Still a shell: every rule lives in the studio engine. This module only moves plain data and
checks that the caller is this browser (token) on this computer (the handler checks the host).
"""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from urllib.parse import quote

from p6ri.gateway.api import Gateway

SIMILAR = 0.6  # a question this close to an existing one is shown before it is saved twice
FIELDS = ("id", "version", "category", "question", "phrasings", "answer", "key", "spoken",
          "audience", "effective", "priority")
ACTIONS = ("approve", "return", "publish", "remove", "restore", "certify")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2",
         ".woff": "font/woff", ".png": "image/png", ".ico": "image/x-icon"}
APP_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
           "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
           "frame-ancestors 'none'")
Response = tuple[int, str, bytes, dict[str, str]]


class StudioApi:
    def __init__(self, gateway: Gateway, role: str, token: str, static: Path | None = None,
                 title: str = "") -> None:
        self._gateway, self._role, self._token = gateway, role, token
        self._static = static.resolve() if static else None
        self._title = title

    def _call(self, command: str, **payload) -> dict:
        return self._gateway.execute(command, payload, role=self._role)

    @staticmethod
    def _json(data: dict, status: int = 200, headers: dict | None = None) -> Response:
        return status, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode(), \
            headers or {}

    def _refuse(self, text: str, status: int = 400) -> Response:
        return self._json({"kind": "error", "text": text, "code": "refused", "data": {}}, status)

    # ----- static files -----

    def static(self, path: str) -> Response:
        name = path.removeprefix("/app").strip("/") or "index.html"
        found = (self._static / name).resolve() if self._static else None
        if not found or self._static not in found.parents or not found.is_file():
            if self._static and not name.startswith("assets"):  # a route inside the app
                found = self._static / "index.html"
            if not found or not found.is_file():
                return 404, "text/plain; charset=utf-8", "ยังไม่ได้สร้างหน้านี้ (web/dist)".encode(), {}
        return 200, TYPES.get(found.suffix, "application/octet-stream"), found.read_bytes(), \
            {"Content-Security-Policy": APP_CSP, "X-Content-Type-Options": "nosniff"}

    # ----- data -----

    def get(self, path: str, query: dict[str, str], who: str) -> Response:
        if path == "/api/meta":
            form = self._call("studio.get")["data"]
            return self._json({"token": self._token, "who": who, "title": self._title,
                               "categories": form["categories"], "audiences": form["audiences"],
                               "stages": self._call("studio.list")["data"]["stages"]})
        if path == "/api/list":
            return self._json(self._call("studio.list", q=query.get("q", ""), stage=query.get("stage", "")))
        if path == "/api/faq":
            return self._json(self._call("studio.get", id=query.get("id", "")))
        if path == "/api/documents":
            return self._json(self._call("studio.documents"))
        return self._refuse("ไม่พบ", 404)

    def post(self, path: str, body: dict, who: str, token: str) -> Response:
        if not secrets.compare_digest(token, self._token):
            return self._refuse("หน้านี้เก่าแล้ว กรุณาโหลดหน้าใหม่", 403)
        action = path.removeprefix("/api/")
        if action == "who":
            name = str(body.get("name", "")).strip()[:60]
            if not name:
                return self._refuse("กรุณาใส่ชื่อ")
            return self._json({"kind": "info", "text": "", "code": "ok", "data": {"who": name}},
                              headers={"Set-Cookie": f"who={quote(name)}; Path=/; Max-Age=31536000; SameSite=Strict"})
        if action == "save":
            return self._save(body, who)
        if action in ACTIONS:
            return self._json(self._call(f"studio.{action}", id=str(body.get("id", "")),
                                         version=str(body.get("version", "")), by=who))
        return self._refuse("ไม่พบ", 404)

    def _save(self, body: dict, who: str) -> Response:
        payload = {k: str(body.get(k, "")) for k in FIELDS}
        if not payload["id"] and not body.get("confirm") and payload["question"].strip():
            found = self._call("retrieval.search", q=payload["question"])["candidates"]
            similar = [c for c in found if c["score"] >= SIMILAR][:3]
            if similar:
                return self._json({"kind": "error", "code": "similar", "data": {"similar": similar},
                                   "text": "มีคำถามคล้ายกันอยู่แล้ว ตรวจก่อนว่าซ้ำหรือไม่"})
        evidence = [{k: str(row.get(k, "")) for k in ("document", "locator", "quote")}
                    for row in body.get("evidence", []) if isinstance(row, dict)]
        return self._json(self._call("studio.save", by=who, evidence=json.dumps(evidence), **payload))
