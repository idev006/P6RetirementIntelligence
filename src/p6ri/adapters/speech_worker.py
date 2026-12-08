"""SpeechPort through a long-running process in the voice environment.

The model stays loaded there, so audio can be made while answering; this side is stdlib only.
One JSON line asks, one JSON line answers.
"""

from __future__ import annotations

import json
import logging
import queue
import subprocess
import threading
from pathlib import Path

from p6ri.adapters.speech_text import Unspeakable

log = logging.getLogger(__name__)


class WorkerSpeech:
    def __init__(self, command: list[str], timeout: float = 20.0) -> None:
        self._command, self._timeout = command, timeout
        self._process: subprocess.Popen | None = None
        self._answers: queue.Queue = queue.Queue()
        self._lock = threading.Lock()  # one request at a time

    def _start(self) -> subprocess.Popen:
        if self._process is None or self._process.poll() is not None:
            self._answers = queue.Queue()
            self._process = subprocess.Popen(self._command, stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, encoding="utf-8")
            threading.Thread(target=self._read, args=(self._process, self._answers),
                             daemon=True).start()
        return self._process

    @staticmethod
    def _read(process: subprocess.Popen, answers: queue.Queue) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put("")  # the process ended

    def synthesize(self, text: str, voice: str, target: Path) -> int:
        """Milliseconds of audio written to target.

        Raises Unspeakable for text that must not be spoken, RuntimeError when the worker fails.
        """
        request = json.dumps({"text": text, "voice": voice, "target": str(target)})
        with self._lock:
            try:
                process = self._start()
                process.stdin.write(request + "\n")
                process.stdin.flush()
                line = self._answers.get(timeout=self._timeout)
                answer = json.loads(line)
            except (OSError, ValueError, queue.Empty) as error:
                self.close()  # a late answer must not be taken for the next request
                raise RuntimeError(f"speech worker failed: {type(error).__name__}") from error
        if "unspeakable" in answer:
            raise Unspeakable(answer["unspeakable"])
        if "ms" not in answer:
            raise RuntimeError(answer.get("error", "speech worker gave no audio"))
        return int(answer["ms"])

    def loaded(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def unload(self) -> None:
        """Free the model after the request in progress; the next request loads it again."""
        with self._lock:
            self.close()

    def close(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process = None
