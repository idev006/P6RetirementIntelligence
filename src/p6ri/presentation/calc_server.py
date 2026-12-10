"""The calculator web app's server: serves the built Vue app and two calls into the calculator engine.

Nothing a person types is logged or stored. Each caller may ask only so often, and a caller who keeps
sending a wrong team code is shut out for a while. Trial mode (unapproved formulas) is switched on per request
by the team's code, compared here; without a configured code nobody is ever in trial mode.
By default it listens on this computer only.
"""

from __future__ import annotations

import hmac
import json
import threading
import time
from collections import deque
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from p6ri.gateway.api import Gateway

BODY_LIMIT = 4_000
INPUT_LIMIT = 40  # characters of one value
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png", ".ico": "image/x-icon"}
POLICY = ("default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
          "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; base-uri 'none'; form-action 'none'")
CALLS_PER_MINUTE = 60  # for one caller; a person filling in the forms needs a handful
WRONG_CODES = 8  # wrong team codes from one caller within WRONG_WINDOW
WRONG_WINDOW = 600
CALLERS_KEPT = 5_000  # so that made-up caller names cannot fill the memory


class Window:
    """How many times each caller did something within the last `seconds`."""

    def __init__(self, most: int, seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._most, self._seconds, self._clock = most, seconds, clock
        self._seen: dict[str, deque] = {}
        self._lock = threading.Lock()

    def _recent(self, caller: str) -> deque:
        if caller not in self._seen and len(self._seen) >= CALLERS_KEPT:
            self._seen.pop(next(iter(self._seen)))
        times = self._seen.setdefault(caller, deque())
        while times and self._clock() - times[0] >= self._seconds:
            times.popleft()
        return times

    def full(self, caller: str) -> bool:
        with self._lock:
            return len(self._recent(caller)) >= self._most

    def add(self, caller: str) -> None:
        with self._lock:
            self._recent(caller).append(self._clock())


class CalcApi:
    def __init__(self, gateway: Gateway, static: Path, trial_code: str = "",
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._calls = Window(CALLS_PER_MINUTE, 60, clock)
        self._wrong = Window(WRONG_CODES, WRONG_WINDOW, clock)
        self._gateway = gateway
        self._static = static.resolve()
        self._code = trial_code

    def _role(self, code: object) -> str:
        ok = bool(self._code) and isinstance(code, str) and hmac.compare_digest(code.encode(), self._code.encode())
        return "trial" if ok else ""

    def post(self, path: str, body: dict, caller: str = "") -> tuple[int, dict]:
        if self._calls.full(caller) or self._wrong.full(caller):
            return 429, {"code": "too_many"}
        self._calls.add(caller)
        role = self._role(body.get("code"))
        if body.get("code") and not role:
            self._wrong.add(caller)
        if path == "/api/calculators":
            return 200, self._gateway.execute("calculator.list", {}, role=role)["data"]
        if path == "/api/compute":
            inputs = body.get("inputs")
            if not isinstance(inputs, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) and len(v) <= INPUT_LIMIT for k, v in inputs.items()):
                return 400, {"code": "bad_request"}
            payload = {**inputs, "rule": str(body.get("rule", ""))}
            reply = self._gateway.execute("calculator.compute", payload, role=role)
            return 200, {"code": reply["code"], "message": reply["text"], **reply["data"]}
        return 404, {"code": "not_found"}

    def file(self, path: str) -> tuple[int, str, bytes]:
        wanted = (self._static / (path.lstrip("/") or "index.html")).resolve()
        if not wanted.is_relative_to(self._static) or wanted.suffix not in TYPES or not wanted.is_file():
            return 404, "text/plain", b"not found"
        return 200, TYPES[wanted.suffix], wanted.read_bytes()


def headers(kind: str, data: bytes) -> list[tuple[str, str]]:
    return [("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", POLICY)]


def parse_body(content_type: str, raw: bytes) -> dict:
    """Raises ValueError. A page of another web site cannot send this content type without being allowed to."""
    if content_type.split(";")[0].strip().lower() != "application/json":
        raise ValueError
    body = json.loads(raw.decode("utf-8"))
    if not isinstance(body, dict):
        raise ValueError
    return body


def wsgi_app(api: CalcApi) -> Callable:
    """The same pages and calls for a web host that runs WSGI."""
    def app(environ: dict, start_response: Callable) -> list[bytes]:
        def send(status: int, kind: str, data: bytes) -> list[bytes]:
            start_response(f"{status} {HTTPStatus(status).phrase}", headers(kind, data))
            return [data]

        method, path = environ["REQUEST_METHOD"], environ.get("PATH_INFO") or "/"
        if method in ("GET", "HEAD"):
            return send(*api.file(path))
        if method != "POST":
            return send(404, "text/plain", b"not found")
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
            if not 0 < length <= BODY_LIMIT:
                raise ValueError
            body = parse_body(environ.get("CONTENT_TYPE", ""), environ["wsgi.input"].read(length))
        except ValueError:
            return send(400, "application/json", b'{"code":"bad_request"}')
        # the host's front end puts the visitor's address in X-Real-IP
        status, reply = api.post(path, body, environ.get("HTTP_X_REAL_IP") or environ.get("REMOTE_ADDR", ""))
        return send(status, "application/json; charset=utf-8", json.dumps(reply, ensure_ascii=False).encode())

    return app


def create_server(gateway: Gateway, port: int, static: Path, trial_code: str = "",
                  host: str = "127.0.0.1") -> ThreadingHTTPServer:
    api = CalcApi(gateway, static, trial_code)

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *args) -> None:  # what people type stays out of the console
            pass

        def _send(self, status: int, kind: str, data: bytes) -> None:
            self.send_response(status)
            for name, value in headers(kind, data):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def _caller(self) -> str:
            # Only this computer can reach the port, so the header comes from the tunnel, which sets it.
            return self.headers.get("Cf-Connecting-Ip") or self.client_address[0]

        def do_GET(self) -> None:
            if self.path == "/health":
                return self._send(200, "text/plain", b"ok")
            self._send(*api.file(self.path.split("?", 1)[0]))

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= BODY_LIMIT:
                    raise ValueError
                body = parse_body(self.headers.get("Content-Type", ""), self.rfile.read(length))
            except ValueError:
                self.close_connection = True
                return self._send(400, "application/json", b'{"code":"bad_request"}')
            status, reply = api.post(self.path, body, self._caller())
            self._send(status, "application/json; charset=utf-8", json.dumps(reply, ensure_ascii=False).encode())

    return ThreadingHTTPServer((host, port), Handler)
