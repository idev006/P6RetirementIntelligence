"""SpeechPort with Google Cloud Text-to-Speech. Used only by the ahead-of-time voice job, never in the request path.

What leaves the machine: the text of an approved spoken version (or a fixed system message), nothing from users.
Cost guard: every request counts its characters in a monthly file and is refused once the limit is reached.
The default limit stays below the free allowance (1,000,000 characters a month for Neural2 and Chirp 3 HD, as the
official price page says), so a mistake in a loop stops before it can cost money. The key is read from .env
(GOOGLE_TTS_API_KEY) and sent in a header, never in the address, and is never printed.
"""

from __future__ import annotations

import base64
import io
import json
import subprocess
import urllib.request
import wave
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from p6ri.adapters.settings import load_settings, require
from p6ri.adapters.speech_text import Unspeakable, speech_text

API = "https://texttospeech.googleapis.com/v1/text:synthesize"
KEY_VARIABLE = "GOOGLE_TTS_API_KEY"
RATE = 24_000
LOUDNESS = "loudnorm=I=-16:TP=-1.5:LRA=11"
MONTHLY_LIMIT = 900_000  # characters; the free allowance is 1,000,000
MAX_REQUEST_CHARS = 1_500  # Google accepts 5,000 bytes a request and a Thai letter is 3 bytes


class QuotaReached(RuntimeError):
    pass


def load_api_key(root: Path, environ=None) -> str:
    import os

    return require(load_settings(root, os.environ if environ is None else environ), KEY_VARIABLE)


def _post(url: str, headers: dict, body: bytes, timeout: float) -> dict:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


class Usage:
    """Characters sent this month, kept in a small file so that the count survives between runs."""

    def __init__(self, path: Path, limit: int = MONTHLY_LIMIT, now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self.path, self.limit, self._now = Path(path), limit, now

    def _month(self) -> str:
        return self._now().strftime("%Y-%m")

    def used(self) -> int:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        return int(data.get("characters", 0)) if data.get("month") == self._month() else 0

    def reserve(self, characters: int) -> None:
        used = self.used()
        if used + characters > self.limit:
            raise QuotaReached(f"the monthly limit of {self.limit} characters would be passed ({used} already used)")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"month": self._month(), "characters": used + characters}), encoding="utf-8")


class GoogleSpeech:
    def __init__(self, api_key: str, voice: str, usage: Usage, language: str = "th-TH",
                 transport: Callable[..., dict] = _post, timeout: float = 30.0, convert: bool = True) -> None:
        self._key, self.voice, self.language = api_key, voice, language
        self._usage, self._transport, self._timeout, self._convert = usage, transport, timeout, convert

    def __repr__(self) -> str:  # never expose the key
        return f"GoogleSpeech(voice={self.voice!r})"

    def wav(self, spoken: str) -> bytes:
        if len(spoken) > MAX_REQUEST_CHARS:
            raise Unspeakable(f"text longer than {MAX_REQUEST_CHARS} characters")
        self._usage.reserve(len(spoken))  # counted before the call: a failed call is never under-counted
        body = json.dumps({"input": {"text": spoken}, "voice": {"languageCode": self.language, "name": self.voice},
                           "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE}}).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8", "X-Goog-Api-Key": self._key}
        return base64.b64decode(self._transport(API, headers, body, self._timeout)["audioContent"])

    def synthesize(self, text: str, target: Path) -> int:
        """Write an m4a of this text and return its length in milliseconds (same contract as VachanaSpeech)."""
        data = self.wav(speech_text(text))
        with wave.open(io.BytesIO(data)) as source:
            milliseconds = round(source.getnframes() / source.getframerate() * 1000)
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        if self._convert:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "wav", "-i", "pipe:0", "-af", LOUDNESS,
                            "-ar", str(RATE), "-c:a", "aac", "-b:a", "64k", str(target)], input=data, check=True)
        else:
            Path(target).write_bytes(data)
        return milliseconds
