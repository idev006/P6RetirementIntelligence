"""Find audio for a text, or make it while answering when the administrator allows (D-14).

A released answer is never spoken by a file made on the spot: a person listens to it first.
"""

from __future__ import annotations

from p6ri.application.ports import AudioLibrary
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.voices import DEFAULT_VOICE


class VoiceEngine:
    name = "voice"
    commands = ("voice.find",)

    def __init__(self, library: AudioLibrary | None = None) -> None:
        self._library = library

    def handle(self, command: Command) -> Reply:
        text = command.payload.get("text", "")
        config = command.config
        voice = config.get("voice.name", DEFAULT_VOICE)
        draft = command.payload.get("test_draft")
        wanted = (config.get("voice.enabled", False) and self._library is not None and text
                  and (not draft or config.get("voice.test_drafts", False)))
        clip = None
        if wanted:
            live = config.get("voice.live", False) and not command.payload.get("released")
            clip = self._library.find(text, voice, unheard=live)
            if clip is None and live:
                clip = self._library.make(text, voice)
        if clip is None:
            return Reply(Kind.ABSTAIN, code="no_audio")
        return Reply(Kind.INFO, code="audio",
                     data={"file": clip.file, "duration_ms": str(clip.duration_ms)})
