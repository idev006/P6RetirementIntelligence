"""Machine listening: transcribe the trial audio and compare it with what was asked for.

Run after voice_trial.py:  .venv-voice/Scripts/python.exe scripts/voice_listen.py
Uses PyThaiASR (Typhoon ASR edge, offline). The recogniser makes its own mistakes and
hides tone errors, so a difference is a place for a person to listen, and no difference
is not proof that the audio is right.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from voice_trial import HOME, OUT, SENTENCES, VOICES  # also sets the path and offline settings
from p6ri.adapters.speech_text import Unspeakable, speech_text

os.environ.setdefault("PYTHAIASR_DATA_DIR", str(HOME / "asr"))
MODEL = "typhoon_asr_edge"


def comparable(text: str) -> str:
    """Same spelling for both sides: numbers in words, no spaces or punctuation."""
    try:
        text = speech_text(text.rstrip(" ."))
    except Unspeakable:
        pass
    return re.sub(r"[^ก-๙a-zA-Z0-9]", "", text)


def differences(expected: str, heard: str) -> list[str]:
    matcher = difflib.SequenceMatcher(None, expected, heard, autojunk=False)
    return [f"{expected[max(0, a - 4):b + 4]} → {heard[max(0, c - 4):d + 4]}"
            for tag, a, b, c, d in matcher.get_opcodes() if tag != "equal"]


def error_rate(expected: str, heard: str) -> float:
    """Character edit distance divided by the expected length."""
    previous = list(range(len(heard) + 1))
    for i, x in enumerate(expected, 1):
        row = [i]
        for j, y in enumerate(heard, 1):
            row.append(min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = row
    return previous[-1] / max(1, len(expected))


def transcribe(audio: Path) -> str:
    from pythaiasr import asr

    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "a.wav"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(audio), "-ac", "1", "-ar", "16000",
                        str(wav)], check=True)
        return str(asr(str(wav), model=MODEL)).strip()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    results: dict = {"model": MODEL, "voices": {}}
    for voice in VOICES:
        rows = []
        for name, written in SENTENCES.items():
            heard = transcribe(OUT / f"{voice}-{name}.m4a")
            expected, got = comparable(speech_text(written)), comparable(heard)
            rows.append({"name": name, "heard": heard, "error_rate": error_rate(expected, got),
                         "negations": [expected.count("ไม่"), got.count("ไม่")],
                         "differences": differences(expected, got)})
        results["voices"][voice] = rows
        mean = sum(r["error_rate"] for r in rows) / len(rows)
        lost = sum(max(0, r["negations"][0] - r["negations"][1]) for r in rows)
        print(f"{voice}: mean character error {mean:.1%}, negations not heard {lost}")
    (OUT / "listening.json").write_text(json.dumps(results, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    for name in SENTENCES:
        print(f"== {name}")
        for voice, rows in results["voices"].items():
            row = next(r for r in rows if r["name"] == name)
            print(f"  {voice} {row['error_rate']:.0%}: {row['heard'][:330]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
