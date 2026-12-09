"""The staff's FAQ screen server: this computer only, one small HTTP front for StudioApi.

No page is drawn here: the Vue app in web/dist is the screen. Requests from another host name
(a web site reaching us through DNS) are refused before anything else happens.
"""

from __future__ import annotations

import json
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from p6ri.gateway.api import Gateway
from p6ri.presentation.studio_api import StudioApi

BODY_LIMIT = 3_000_000  # a pasted legal text can be about 2 MB


def create_server(gateway: Gateway, port: int, static: Path | None = None,
                  title: str = "") -> ThreadingHTTPServer:
    api = StudioApi(gateway, static, title)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:  # names and content stay out of the console
            pass

        def _local(self) -> bool:
            return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}",
                                                    f"localhost:{self.server.server_port}")

        def _sid(self) -> str:
            found = SimpleCookie(self.headers.get("Cookie", "")).get("sid")
            return found.value if found else ""

        def _send(self, status: int, kind: str, data: bytes, headers: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if not self._local():
                return self._send(403, "text/plain", b"forbidden")
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/":
                return self._send(303, "text/plain", b"", {"Location": "/app/"})
            if url.path.startswith("/api/"):
                return self._send(*api.get(url.path, query, self._sid()))
            if url.path == "/app" or url.path.startswith("/app/"):
                return self._send(*api.static(url.path))
            self._send(404, "text/plain", b"not found")

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length > BODY_LIMIT:
                self.close_connection = True  # the body is not read, so the connection cannot be reused
                return self._send(413, "text/plain", b"too large")
            if not self._local() or not 0 < length or not self.path.startswith("/api/"):
                return self._send(403, "text/plain", b"forbidden")
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, "text/plain", b"bad request")
            self._send(*api.post(urlsplit(self.path).path, body, self._sid(),
                                 self.headers.get("X-Token", ""), self.headers.get("X-Studio", "")))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
