"""What the cloud speech adapters share: a monthly character count with a hard limit, and the wav to m4a step."""

from __future__ import annotations

import io
import json
import subprocess
import wave
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

RATE = 24_000
LOUDNESS = "loudnorm=I=-16:TP=-1.5:LRA=11"  # clear on a phone speaker, as for the voice made in this machine


class QuotaReached(RuntimeError):
    pass


class Usage:
    """Characters sent this month, kept in a small file so that the count survives between runs."""

    def __init__(self, path: Path, limit: int, now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self.path, self.limit, self._now = Path(path), limit, now

    def _month(self) -> str:
        return self._now().strftime("%Y-%m")

    def used(self) -> int:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        return int(data.get("characters", 0)) if data.get("month") == self._month() else 0

    def left(self) -> int:
        return max(self.limit - self.used(), 0)

    def reserve(self, characters: int) -> None:
        used = self.used()
        if used + characters > self.limit:
            raise QuotaReached(f"the monthly limit of {self.limit} characters would be passed ({used} already used)")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"month": self._month(), "characters": used + characters}), encoding="utf-8")


def to_m4a(data: bytes, target: Path, convert: bool = True) -> int:
    """Write the wav as m4a (or as it is when convert is False) and return its length in milliseconds."""
    with wave.open(io.BytesIO(data)) as source:
        milliseconds = round(source.getnframes() / source.getframerate() * 1000)
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    if convert:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "wav", "-i", "pipe:0", "-af", LOUDNESS,
                        "-ar", str(RATE), "-c:a", "aac", "-b:a", "64k", str(target)], input=data, check=True)
    else:
        Path(target).write_bytes(data)
    return milliseconds
