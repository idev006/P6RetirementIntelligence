"""The calculator web app's server: serves the built Vue app and two calls into the calculator engine.

Nothing a person types is logged or stored. Trial mode (unapproved formulas) is switched on per request
by the team's code, compared here; without a configured code nobody is ever in trial mode.
By default it listens on this computer only.
"""

from __future__ import annotations

import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from p6ri.gateway.api import Gateway

BODY_LIMIT = 4_000
INPUT_LIMIT = 40  # characters of one value
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png", ".ico": "image/x-icon"}
POLICY = ("default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
          "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; base-uri 'none'; form-action 'none'")


class CalcApi:
    def __init__(self, gateway: Gateway, static: Path, trial_code: str = "") -> None:
        self._gateway = gateway
        self._static = static.resolve()
        self._code = trial_code

    def _role(self, code: object) -> str:
        ok = bool(self._code) and isinstance(code, str) and hmac.compare_digest(code.encode(), self._code.encode())
        return "trial" if ok else ""

    def post(self, path: str, body: dict) -> tuple[int, dict]:
        role = self._role(body.get("code"))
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


def create_server(gateway: Gateway, port: int, static: Path, trial_code: str = "",
                  host: str = "127.0.0.1") -> ThreadingHTTPServer:
    api = CalcApi(gateway, static, trial_code)

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *args) -> None:  # what people type stays out of the console
            pass

        def _send(self, status: int, kind: str, data: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", POLICY)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._send(*api.file(self.path.split("?", 1)[0]))

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length") or 0)
                # a page of another web site cannot send this content type without being allowed to
                if not 0 < length <= BODY_LIMIT or self.headers.get_content_type() != "application/json":
                    raise ValueError
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                return self._send(400, "application/json", b'{"code":"bad_request"}')
            status, reply = api.post(self.path, body)
            self._send(status, "application/json; charset=utf-8", json.dumps(reply, ensure_ascii=False).encode())

    return ThreadingHTTPServer((host, port), Handler)
