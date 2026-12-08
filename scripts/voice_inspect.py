"""What the voice model will actually pronounce, and simple checks of the audio.

Run with the voice environment:  .venv-voice/Scripts/python.exe scripts/voice_inspect.py
This is not listening: it shows the sound units sent to the model, characters the model
silently drops, and loudness or pause problems. A person still has to listen.
"""

from __future__ import annotations

import subprocess
import sys

from voice_trial import OUT, SENTENCES  # also sets the cache and offline settings
from p6ri.adapters.speech_text import speech_text

PROBES = [  # single words and phrases whose reading must be right
    "กอบอขอ", "กอ บอ ขอ", "กองทุนบำเหน็จบำนาญข้าราชการ", "บำเหน็จ", "บำนาญ", "ดำรงชีพ", "ตกทอด",
    "ทายาท", "มาตรา", "ทับ", "ไม่", "ไม่ได้เป็น", "เว้นแต่", "เกษียณ", "ภูธร", "อำนวยการ", "ฌาปนกิจ",
    "ห้าสิบเจ็ด", "ยี่สิบเอ็ด", "สองแสน", "เปอร์เซ็นต์", "ผู้รับบำนาญ", "สมาชิกภาพ", "ประเดิม",
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    from pythaitts.pretrained.makham import MakHamTTS

    model = MakHamTTS()
    vocabulary = model._vocab
    print("max phonemes:", model.MAX_PHONEMES)
    dropped: dict[str, int] = {}

    def show(text: str) -> str:
        phonemes = model._text_to_phonemes(text)
        for c in phonemes:
            if c not in vocabulary:
                dropped[c] = dropped.get(c, 0) + 1
        return phonemes

    for word in PROBES:
        print(f"{word}\t{show(word)}")
    for name, text in SENTENCES.items():
        print(f"== {name} ({len(show(speech_text(text)))} phonemes)\n{show(speech_text(text))}")
    print("dropped by the model:", {f"U+{ord(k):04X} {k}": v for k, v in dropped.items()} or "nothing")

    for voice in ("makham-female", "makham-male", "paradee-small"):
        report = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(OUT / f"ALL-{voice}.m4a"), "-af",
             "volumedetect,silencedetect=noise=-40dB:d=0.7", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
        wanted = [line.split("] ", 1)[-1] for line in report.splitlines()
                  if "mean_volume" in line or "max_volume" in line or "silence_duration" in line]
        print(voice, wanted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
