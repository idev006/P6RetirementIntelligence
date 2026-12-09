"""Speech made while answering: a cloud voice through its service, any other voice through the local worker.

Used by the audio catalog's `make`. The catalog keeps every file it makes under a key of (voice, text), so a clip that
was made once is found again and never made (or counted against the service's limit) a second time.
Only the text of the reply goes to the cloud service, never the user's message. A service that is not set up, is at
its monthly limit or fails raises an error the catalog already turns into "no audio": the answer stays text.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from p6ri.domain.voices import is_cloud


class VoiceSpeech:
    def __init__(self, local=None, cloud: Callable[[str], object] | None = None) -> None:
        self._local, self._cloud_for = local, cloud
        self._cloud = None  # the engine of the cloud voice in use, built on first use

    def synthesize(self, text: str, voice: str, target: Path) -> int:
        if is_cloud(voice):
            if self._cloud_for is None:
                raise RuntimeError("no cloud speech service is set up")
            if self._cloud is None or getattr(self._cloud, "voice_id", "") != voice:
                self._cloud = self._cloud_for(voice)  # built on first use: a missing key is an error only then
                self._cloud.voice_id = voice
            return self._cloud.synthesize(text, target)
        if self._local is None:
            raise RuntimeError("the local voice is not installed")
        return self._local.synthesize(text, voice, target)

    def loaded(self) -> bool:
        return bool(self._local and self._local.loaded())
