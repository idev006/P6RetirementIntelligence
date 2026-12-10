"""The webhook as a WSGI application, for a web host that runs no long-lived process or thread.

The same paths as webhook_server, but a message is answered before the request returns.
Anything else goes to `other` (the calculator).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from http import HTTPStatus

from p6ri.infrastructure.webhook_server import AUDIO, MAX_BODY, PATH, byte_range

log = logging.getLogger(__name__)
PAGE_POLICY = "default-src 'none'; style-src 'unsafe-inline'"


def line_app(receive: Callable, process: Callable, other: Callable,
             audio: Callable | None = None,
             pages: dict[str, Callable[[], bytes | None]] | None = None) -> Callable:
    """receive(body, signature) -> (status, items); each item is given to process() at once."""

    def app(environ: dict, start_response: Callable) -> list[bytes]:
        method, path = environ["REQUEST_METHOD"], environ.get("PATH_INFO") or "/"

        def send(status: int, headers: list | None = None, data: bytes = b"") -> list[bytes]:
            start_response(f"{status} {HTTPStatus(status).phrase}",
                           [*(headers or []), ("Content-Length", str(len(data)))])
            return [] if method == "HEAD" else [data]

        if path == PATH and method == "POST":
            length = environ.get("CONTENT_LENGTH", "")
            if not length.isdigit() or int(length) > MAX_BODY:
                return send(413)
            try:
                status, items = receive(environ["wsgi.input"].read(int(length)),
                                        environ.get("HTTP_X_LINE_SIGNATURE", ""))
                for item in items:
                    process(item)
            except Exception as exc:  # an error status lets the channel redeliver
                log.error("receive failed: %s", type(exc).__name__)
                status = 500
            return send(status)
        if method in ("GET", "HEAD"):
            if path == "/health":
                return send(200)
            wanted = AUDIO.fullmatch(path)
            if wanted:
                data = audio(wanted[1]) if audio else None
                if data is None:
                    return send(404)
                part = byte_range(environ.get("HTTP_RANGE", ""), len(data))
                start, end = part or (0, len(data) - 1)
                extra = [("Content-Range", f"bytes {start}-{end}/{len(data)}")] if part else []
                return send(206 if part else 200, [("Content-Type", "audio/mp4"), ("Accept-Ranges", "bytes"),
                                                   *extra], data[start:end + 1])
            if pages and path in pages:
                data = pages[path]()
                if data is None:
                    return send(404)
                return send(200, [("Content-Type", "text/html; charset=utf-8"),
                                  ("Content-Security-Policy", PAGE_POLICY),
                                  ("X-Content-Type-Options", "nosniff")], data)
        return other(environ, start_response)

    return app
