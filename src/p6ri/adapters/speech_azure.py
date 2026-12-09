"""SpeechPort with Azure AI Speech (REST). Used only by the ahead-of-time voice job, never in the request path.

Same guards as the Google adapter: only approved text leaves the machine, characters are counted in a monthly file
and stop at a limit below the free allowance (F0: 500,000 neural characters a month, per the Azure price page),
the key comes from .env (AZURE_SPEECH_KEY, AZURE_SPEECH_REGION) and goes in a header, never in the address.
"""

from __future__ import annotations

import os
import urllib.request
from collections.abc import Callable
from pathlib import Path
from xml.sax.saxutils import escape

from p6ri.adapters.settings import load_settings, require
from p6ri.adapters.speech_common import QuotaReached, Usage, to_m4a  # noqa: F401  (re-exported)
from p6ri.adapters.speech_text import Unspeakable, speech_text

KEY_VARIABLE, REGION_VARIABLE = "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"
MONTHLY_LIMIT = 400_000  # characters; the free allowance is 500,000
MAX_REQUEST_CHARS = 1_500
OUTPUT = "riff-24khz-16bit-mono-pcm"


def load_credentials(root: Path, environ=None) -> tuple[str, str]:
    settings = load_settings(root, os.environ if environ is None else environ)
    return require(settings, KEY_VARIABLE), require(settings, REGION_VARIABLE)


def _post(url: str, headers: dict, body: bytes, timeout: float) -> bytes:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class AzureSpeech:
    name = "azure"

    def __init__(self, api_key: str, region: str, voice: str, usage: Usage, language: str = "th-TH",
                 transport: Callable[..., bytes] = _post, timeout: float = 30.0, convert: bool = True) -> None:
        self._key, self._region, self.voice, self.language = api_key, region, voice, language
        self.usage, self._transport, self._timeout, self._convert = usage, transport, timeout, convert

    def __repr__(self) -> str:  # never expose the key
        return f"AzureSpeech(voice={self.voice!r}, region={self._region!r})"

    def wav(self, spoken: str) -> bytes:
        if len(spoken) > MAX_REQUEST_CHARS:
            raise Unspeakable(f"text longer than {MAX_REQUEST_CHARS} characters")
        self.usage.reserve(len(spoken))
        ssml = (f"<speak version='1.0' xml:lang='{self.language}'><voice xml:lang='{self.language}' name='{self.voice}'>"
                f"{escape(spoken)}</voice></speak>")
        headers = {"Ocp-Apim-Subscription-Key": self._key, "Content-Type": "application/ssml+xml",
                   "X-Microsoft-OutputFormat": OUTPUT, "User-Agent": "p6ri-voice-job"}
        url = f"https://{self._region}.tts.speech.microsoft.com/cognitiveservices/v1"
        return self._transport(url, headers, ssml.encode("utf-8"), self._timeout)

    def synthesize(self, text: str, target: Path) -> int:
        return to_m4a(self.wav(speech_text(text)), target, self._convert)
