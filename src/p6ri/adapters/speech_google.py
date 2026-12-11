"""SpeechPort with Google Cloud Text-to-Speech. Used only by the ahead-of-time voice job, never in the request path.

What leaves the machine: the text of an approved spoken version (or a fixed system message), nothing from users.
Cost guard: every request counts its characters in a monthly file and is refused once the limit is reached.
The default limit stays below the free allowance (1,000,000 characters a month for Neural2 and Chirp 3 HD, as the
official price page says), so a mistake in a loop stops before it can cost money. The key is read from .env
(GOOGLE_TTS_API_KEY) and sent in a header, never in the address, and is never printed.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.request
from collections.abc import Callable
from pathlib import Path

from p6ri.adapters.settings import load_settings, require
from p6ri.adapters.speech_common import RATE, QuotaReached, Usage, to_m4a  # noqa: F401  (re-exported)
from p6ri.adapters.speech_text import Unspeakable, chunks, speech_text

API = "https://texttospeech.googleapis.com/v1/text:synthesize"
KEY_VARIABLE = "GOOGLE_TTS_API_KEY"
MONTHLY_LIMIT = 900_000  # characters; the free allowance is 1,000,000
MAX_REQUEST_CHARS = 1_500  # Google accepts 5,000 bytes a request and a Thai letter is 3 bytes


SENTENCE_CHARACTERS = 110  # Google refuses a "sentence" that is too long, and Thai text has no full stops


# Where a long run of Thai may take a breath: before a word that starts a new part of the thought.
_BEFORE = ("หรือ", "และ", "ซึ่ง", "แต่", "โดย", "ตาม", "เพื่อ")


def breathe(phrase: str, limit: int) -> list[str]:
    """A phrase too long to be one sentence, cut before a joining word. One with no such word stays whole."""
    parts = []
    while len(phrase) > limit:
        cut = max(phrase.rfind(word, limit // 3, limit) for word in _BEFORE)
        if cut <= 0:
            break
        parts.append(phrase[:cut])
        phrase = phrase[cut:]
    return [*parts, phrase]


def sentences(spoken: str) -> str:
    """Mark where a Thai phrase may end with a full stop, so no sentence is too long: at real line breaks,
    and otherwise at the spaces between phrases."""
    ready = []
    for line in spoken.split("\n"):
        if line.strip():
            words = " ".join(part for word in line.split() for part in breathe(word, SENTENCE_CHARACTERS))
            ready += chunks(words, SENTENCE_CHARACTERS)
    return ". ".join(ready)


def load_api_key(root: Path, environ=None) -> str:
    return require(load_settings(root, os.environ if environ is None else environ), KEY_VARIABLE)


def _post(url: str, headers: dict, body: bytes, timeout: float) -> dict:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


class GoogleSpeech:
    name = "google"

    def __init__(self, api_key: str, voice: str, usage: Usage, language: str = "th-TH",
                 transport: Callable[..., dict] = _post, timeout: float = 30.0, convert: bool = True) -> None:
        self._key, self.voice, self.language = api_key, voice, language
        self.usage, self._transport, self._timeout, self._convert = usage, transport, timeout, convert

    def __repr__(self) -> str:  # never expose the key
        return f"GoogleSpeech(voice={self.voice!r})"

    def wav(self, spoken: str) -> bytes:
        if len(spoken) > MAX_REQUEST_CHARS:
            raise Unspeakable(f"text longer than {MAX_REQUEST_CHARS} characters")
        spoken = sentences(spoken)
        self.usage.reserve(len(spoken))  # counted before the call: a failed call is never under-counted
        body = json.dumps({"input": {"text": spoken}, "voice": {"languageCode": self.language, "name": self.voice},
                           "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE}}).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8", "X-Goog-Api-Key": self._key}
        return base64.b64decode(self._transport(API, headers, body, self._timeout)["audioContent"])

    def synthesize(self, text: str, target: Path) -> int:
        """Write an m4a of this text and return its length in milliseconds (same contract as VachanaSpeech)."""
        return to_m4a(self.wav(speech_text(text)), target, self._convert)
