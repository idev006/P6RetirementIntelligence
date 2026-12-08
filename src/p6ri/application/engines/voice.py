"""Find approved audio for a text. Nothing is synthesised while answering."""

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
        enabled = command.config.get("voice.enabled", False)
        voice = command.config.get("voice.name", DEFAULT_VOICE)
        clip = self._library.find(text, voice) if enabled and self._library and text else None
        if clip is None:
            return Reply(Kind.ABSTAIN, code="no_audio")
        return Reply(Kind.INFO, code="audio",
                     data={"file": clip.file, "duration_ms": str(clip.duration_ms)})
