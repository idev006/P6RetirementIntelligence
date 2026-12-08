"""Small HTTP server for local testing: acknowledge first, process in one worker thread."""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger(__name__)
PATH = "/line/webhook"
MAX_BODY = 256 * 1024


def create_server(receive: Callable, process: Callable, host: str = "127.0.0.1",
                  port: int = 8788) -> ThreadingHTTPServer:
    """receive(body, signature) -> (status, items); each item is later given to process()."""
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
            self._end(200 if self.path == "/health" else 404)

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
