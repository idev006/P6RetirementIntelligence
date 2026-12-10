"""The data side of the staff screen: sign-in, JSON for the Vue app, and the app's static files.

Still a shell. Rules, roles and passwords are the engines'; this module keeps who is signed in
(a random cookie the browser cannot read, held in memory) and moves plain data.
"""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import Callable
from pathlib import Path

from p6ri.gateway.api import Gateway

SIMILAR = 0.6  # a question this close to an existing one is shown before it is saved twice
SESSION_SECONDS = 8 * 3600  # signed in this long after the last use
FIELDS = ("id", "version", "category", "question", "phrasings", "answer", "key", "spoken",
          "audience", "effective", "priority")
ACTIONS = ("approve", "return", "publish", "remove", "restore", "certify")
USER_ACTIONS = ("add", "role", "reset", "enable", "disable")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2",
         ".woff": "font/woff", ".png": "image/png", ".ico": "image/x-icon"}
APP_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
           "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
           "frame-ancestors 'none'")
Response = tuple[int, str, bytes, dict[str, str]]


class StudioApi:
    def __init__(self, gateway: Gateway, static: Path | None = None, title: str = "",
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._gateway = gateway
        self._static = static.resolve() if static else None
        self._title = title
        self._clock = clock
        self._sessions: dict[str, dict] = {}

    def _call(self, command: str, auth: str = "", /, **payload) -> dict:
        """auth is the signed-in role; payload may itself carry a field named role."""
        return self._gateway.execute(command, payload, role=auth)

    @staticmethod
    def _json(data: dict, status: int = 200, headers: dict | None = None) -> Response:
        return status, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode(), \
            headers or {}

    def _refuse(self, text: str, status: int = 400, code: str = "refused") -> Response:
        return self._json({"kind": "error", "text": text, "code": code, "data": {}}, status)

    # ----- who is signed in -----

    def _who(self, sid: str) -> dict | None:
        """The session with the person's current role, or None (and forgotten) if it is over."""
        session = self._sessions.get(sid)
        if not session:
            return None
        found = self._call("staff.who", name=session["name"]) if session["expires"] > self._clock() else None
        if not found or found["kind"] == "error":
            self._sessions.pop(sid, None)  # signed out, timed out, or the account was closed
            return None
        session["expires"] = self._clock() + SESSION_SECONDS
        return {**session, "name": found["data"]["name"], "role": found["data"]["role"]}

    def _start(self, name: str, role: str) -> Response:
        sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(16)
        self._sessions[sid] = {"name": name, "csrf": csrf, "expires": self._clock() + SESSION_SECONDS}
        return self._json({"kind": "info", "text": "", "code": "ok", "data": {"name": name, "role": role}},
                          headers={"Set-Cookie": f"sid={sid}; Path=/; HttpOnly; SameSite=Strict"})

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

    def get(self, path: str, query: dict[str, str], sid: str) -> Response:
        user = self._who(sid)
        if path == "/api/meta":
            return self._json(self._meta(user))
        if not user:
            return self._refuse("กรุณาเข้าสู่ระบบ", 401, "auth")
        role = user["role"]
        if path == "/api/list":
            return self._json(self._call("studio.list", role, q=query.get("q", ""), stage=query.get("stage", ""),
                                         category=query.get("category", ""), page=query.get("page", ""),
                                         size=query.get("size", "")))
        if path == "/api/faq":
            return self._json(self._call("studio.get", role, id=query.get("id", "")))
        if path == "/api/documents":
            return self._json(self._call("studio.documents", role))
        if path == "/api/daily":
            return self._json(self._call("daily.status", role))
        if path == "/api/queue":
            return self._json(self._call("studio.queue", role, page=query.get("page", ""), size=query.get("size", "")))
        if path == "/api/unmet":
            return self._json(self._call("studio.unmet", role, days=query.get("days", ""), kind=query.get("kind", "")))
        if path == "/api/lessons":
            return self._json(self._call("studio.lessons", role))
        if path == "/api/users":
            return self._json(self._call("staff.list", role))
        return self._refuse("ไม่พบ", 404)

    def _meta(self, user: dict | None) -> dict:
        status = self._call("staff.status")["data"]
        meta = {"title": self._title, "setup": bool(status["setup"]), "roles": status["roles"],
                "permissions": status["needs"], "user": None, "csrf": ""}
        if user:
            form = self._call("studio.get", user["role"])["data"]
            meta |= {"user": {"name": user["name"], "role": user["role"]}, "csrf": user["csrf"],
                     "categories": form["categories"], "audiences": form["audiences"],
                     "stages": self._call("studio.list", user["role"])["data"]["stages"]}
        return meta

    def post(self, path: str, body: dict, sid: str, csrf: str, marker: str) -> Response:
        if marker != "1":  # a page on another site cannot add this header without our consent
            return self._refuse("ไม่อนุญาต", 403)
        action = path.removeprefix("/api/")
        text = {k: str(body.get(k, "")) for k in ("name", "password", "old", "new", "role")}
        if action in ("login", "setup"):
            reply = self._call(f"staff.{action}", name=text["name"], password=text["password"])
            if reply["kind"] == "error":
                return self._json(reply)
            return self._start(reply["data"]["name"], reply["data"]["role"])
        user = self._who(sid)
        if not user:
            return self._refuse("กรุณาเข้าสู่ระบบ", 401, "auth")
        if not secrets.compare_digest(csrf, user["csrf"]):
            return self._refuse("หน้านี้เก่าแล้ว กรุณาโหลดหน้าใหม่", 403)
        role, name = user["role"], user["name"]
        if action == "logout":
            self._sessions.pop(sid, None)
            return self._json({"kind": "info", "text": "", "code": "ok", "data": {}},
                              headers={"Set-Cookie": "sid=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})
        if action == "password":
            return self._json(self._call("staff.password", role, name=name, old=text["old"], new=text["new"]))
        if action.startswith("users/") and action.removeprefix("users/") in USER_ACTIONS:
            fields = {k: v for k, v in text.items() if k in ("name", "role", "password") and v}
            return self._json(self._call(f"staff.{action.removeprefix('users/')}", role, **fields))
        if action == "save":
            return self._save(body, user)
        if action == "documents/add":
            return self._json(self._call("studio.document_add", role, by=name, title=str(body.get("title", "")),
                                         issuer=str(body.get("issuer", "")), text=str(body.get("text", ""))))
        if action == "daily_run":
            return self._json(self._call("daily.run", role, by=name))
        if action == "lesson":
            return self._json(self._call("studio.lesson", role, by=name, key=str(body.get("key", "")),
                                         decision=str(body.get("decision", ""))))
        if action == "resolve":
            return self._json(self._call("studio.resolve", role, by=name, finding=str(body.get("finding", "")),
                                         resolution=str(body.get("resolution", ""))))
        if action in ACTIONS or action == "open_evidence":
            return self._json(self._call(f"studio.{action}", role, id=str(body.get("id", "")),
                                         version=str(body.get("version", "")), by=name))
        return self._refuse("ไม่พบ", 404)

    def _save(self, body: dict, user: dict) -> Response:
        payload = {k: str(body.get(k, "")) for k in FIELDS}
        if not payload["id"] and not body.get("confirm") and payload["question"].strip():
            found = self._call("retrieval.search", q=payload["question"])["candidates"]
            similar = [c for c in found if c["score"] >= SIMILAR][:3]
            if similar:
                return self._json({"kind": "error", "code": "similar", "data": {"similar": similar},
                                   "text": "มีคำถามคล้ายกันอยู่แล้ว ตรวจก่อนว่าซ้ำหรือไม่"})
        evidence = [{k: str(row.get(k, "")) for k in ("document", "locator", "quote")}
                    for row in body.get("evidence", []) if isinstance(row, dict)]
        return self._json(self._call("studio.save", user["role"], by=user["name"],
                                     evidence=json.dumps(evidence), **payload))
