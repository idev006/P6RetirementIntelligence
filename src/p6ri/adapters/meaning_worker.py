"""MeaningSearch through a long-running process in the search environment; this side is stdlib only.

It is an extra: whenever it is not ready, slow or broken, it gives nothing and the search by letters goes on alone.
The index is made in the background, so nobody waits for it.
"""

from __future__ import annotations

import json
import logging
import queue
import subprocess
import threading

from p6ri.application.ports import SearchCatalog, change_token

log = logging.getLogger(__name__)
RETRY_AFTER = 20  # questions to let pass after a failure before starting the process again


class WorkerMeaning:
    def __init__(self, command: list[str], catalog: SearchCatalog, timeout: float = 3.0,
                 index_timeout: float = 300.0) -> None:
        self._command, self._catalog = command, catalog
        self._timeout, self._index_timeout = timeout, index_timeout
        self._process: subprocess.Popen | None = None
        self._answers: queue.Queue = queue.Queue()
        self._lock = threading.Lock()  # one request at a time
        self._token: object = None
        self._ready = False
        self._building: threading.Thread | None = None
        self._skip = 0

    def _ask(self, request: dict, timeout: float) -> dict:
        if self._process is None or self._process.poll() is not None:
            self._answers = queue.Queue()
            self._process = subprocess.Popen(self._command, stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, encoding="utf-8")
            threading.Thread(target=self._read, args=(self._process, self._answers), daemon=True).start()
        self._process.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
        self._process.stdin.flush()
        return json.loads(self._answers.get(timeout=timeout))

    @staticmethod
    def _read(process: subprocess.Popen, answers: queue.Queue) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put("")  # the process ended

    def _build(self) -> None:
        with self._lock:
            try:
                token = change_token(self._catalog)
                texts = [[e.faq_id, text] for e in self._catalog.entries() for text in (e.question, *e.aliases)]
                done = self._ask({"index": texts}, self._index_timeout)
                if done.get("indexed") != len(texts):
                    raise ValueError(done.get("error", "index incomplete"))
                self._token, self._ready = token, True
            except Exception as error:  # the bot must go on without it
                log.warning("search by meaning not ready: %s", type(error).__name__)
                self._fail()

    def prepare(self) -> None:
        """Make or refresh the index in the background."""
        if self._building is None or not self._building.is_alive():
            self._building = threading.Thread(target=self._build, daemon=True)
            self._building.start()

    def wait(self, timeout: float = 300.0) -> bool:
        if self._building is not None:
            self._building.join(timeout)
        return self._ready

    def rank(self, question: str, limit: int) -> list[str]:
        if self._skip:
            self._skip -= 1
            return []
        if not self._ready:
            self.prepare()
            return []
        if change_token(self._catalog) != self._token:  # edited: refresh, answer from the old index meanwhile
            self.prepare()
        if not self._lock.acquire(timeout=self._timeout):
            return []
        try:
            ids = self._ask({"query": question, "limit": limit}, self._timeout).get("ids", [])
            return [i for i in ids if isinstance(i, str)]
        except Exception as error:
            log.warning("search by meaning failed: %s", type(error).__name__)
            self._fail()
            return []
        finally:
            self._lock.release()

    def _fail(self) -> None:
        self._ready, self._skip = False, RETRY_AFTER
        self.close()  # a late answer must not be taken for the next question

    def close(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process = None
