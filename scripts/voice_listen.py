"""Machine listening: transcribe the trial audio and compare it with what was asked for.

Run after voice_trial.py:  .venv-voice/Scripts/python.exe scripts/voice_listen.py
The recogniser makes its own mistakes and hides tone errors, so a difference is a place
for a person to listen, and no difference is not proof that the audio is right.
"""

from __future__ import annotations

import difflib
import json
import re
import subprocess
import sys

from speech_text import Unspeakable, speech_text
from voice_trial import OUT, SENTENCES, VOICES  # also sets the cache location

MODEL = "Systran/faster-whisper-small"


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


def decode(path):
    """16 kHz mono samples via ffmpeg (the installed av release breaks the built-in reader)."""
    import numpy

    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                          "-ar", "16000", "-"], capture_output=True, check=True).stdout
    return numpy.frombuffer(raw, dtype=numpy.float32)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    from faster_whisper import WhisperModel

    model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    # Left to itself the model writes "สองแสน" as "200"; forbid digits so it writes what it hears.
    tokens = range(max(model.hf_tokenizer.get_vocab().values()) + 1)
    digits = [i for i in tokens if any(c.isdigit() for c in model.hf_tokenizer.decode([i]))]
    results: dict = {"model": MODEL, "voices": {}}
    for voice in VOICES:
        rows = []
        for name, written in SENTENCES.items():
            segments, _ = model.transcribe(decode(OUT / f"{voice}-{name}.m4a"), language="th",
                                           beam_size=5, condition_on_previous_text=False,
                                           suppress_tokens=[-1, *digits],
                                           temperature=0.0,  # no retries,
                                           max_new_tokens=300)  # and no endless repetition
            heard = "".join(s.text for s in segments).strip()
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
            print(f"  {voice} {row['error_rate']:.0%}: {row['heard'][:230]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
