"""Small HTTP server for local testing: acknowledge first, process in one worker thread."""

from __future__ import annotations

import logging
import queue
import re
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger(__name__)
PATH = "/line/webhook"
MAX_BODY = 256 * 1024
AUDIO = re.compile(r"/audio/([0-9a-f]{32}\.m4a)")


def create_server(receive: Callable, process: Callable, host: str = "127.0.0.1",
                  port: int = 8788, audio: Callable | None = None,
                  pages: dict[str, Callable[[], bytes | None]] | None = None) -> ThreadingHTTPServer:
    """receive(body, signature) -> (status, items); each item is later given to process().
    pages: public web pages by path, each made when asked for."""
    pending: queue.Queue = queue.Queue(maxsize=100)

    def worker() -> None:  # one worker keeps turn order and avoids concurrent session writes
        while True:
            process(pending.get())
            pending.task_done()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _end(self, status: int) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            wanted = AUDIO.fullmatch(self.path)
            if wanted and audio:
                return self._file(audio(wanted[1]))
            page = (pages or {}).get(self.path.split("?")[0])
            if page:
                return self._page(page())
            self._end(200 if self.path == "/health" else 404)

        do_HEAD = do_GET

        def _page(self, data: bytes | None) -> None:
            if data is None:
                return self._end(404)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(data)

        def _file(self, data: bytes | None) -> None:
            if data is None:
                return self._end(404)
            start, end = 0, len(data) - 1
            asked = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if asked and int(asked[1]) <= end:  # players on phones ask for ranges
                start, end = int(asked[1]), min(int(asked[2] or end), end)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", "audio/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(data[start:end + 1])

        def do_POST(self) -> None:
            length = self.headers.get("Content-Length", "")
            if self.path != PATH:
                return self._end(404)
            if not length.isdigit() or int(length) > MAX_BODY:
                return self._end(413)
            try:
                status, items = receive(self.rfile.read(int(length)),
                                        self.headers.get("x-line-signature", ""))
                for item in items:
                    pending.put_nowait(item)
            except Exception as exc:  # an error status lets the channel redeliver
                log.error("receive failed: %s", type(exc).__name__)
                status = 500
            self._end(status)

        def log_message(self, format: str, *args) -> None:
            pass  # request lines are not logged

    threading.Thread(target=worker, daemon=True).start()
    server = ThreadingHTTPServer((host, port), Handler)
    server.pending = pending
    return server
