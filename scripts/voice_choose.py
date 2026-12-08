"""Make several readings of one phrase so that a person can pick the right one.

  .venv-voice/Scripts/python.exe scripts/voice_choose.py

Writes data/voice/out/CHOOSE-kbkh.m4a: the same sentence read four ways, each announced.
"""

from __future__ import annotations

import subprocess

from voice_trial import LOUDNESS, OUT, RATE  # also sets the cache and offline settings

BEFORE, AFTER = "ท่านเป็นสมาชิก", "หรือ ไม่"
VOICE = "newvoice_female"


def main() -> int:
    import numpy
    import soundfile
    from pythaitts import TTS

    engine = TTS(pretrained="makham")

    def say(text: str, speed: float = 1.0):
        return engine.tts(text, return_type="waveform", speaker_idx=VOICE, speed=speed)

    def gap(seconds: float):
        return numpy.zeros(int(RATE * seconds), dtype="float32")

    one_by_one = [x for letter in ("กอ", "บอ", "ขอ") for x in (say(letter), gap(0.06))]
    variants = {
        "แบบที่หนึ่ง": [say(f"{BEFORE} กอ บอ ขอ {AFTER}")],
        "แบบที่สอง": [say(BEFORE), gap(0.1), *one_by_one, gap(0.06), say(AFTER)],
        "แบบที่สาม": [say(BEFORE), gap(0.1), say("กอ บอ ขอ", speed=0.75), gap(0.1), say(AFTER)],
        "แบบที่สี่": [say(f"{BEFORE} กองทุนบำเหน็จบำนาญ ข้าราชการ {AFTER}", speed=1.0)],
    }
    pieces = []
    for label, parts in variants.items():
        pieces += [say(label), gap(0.4), *parts, gap(1.0)]
    wav, m4a = OUT / "choose.wav", OUT / "CHOOSE-kbkh.m4a"
    soundfile.write(wav, numpy.concatenate(pieces), RATE)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", LOUDNESS, "-ar",
                    str(RATE), "-c:a", "aac", "-b:a", "64k", str(m4a)], check=True)
    wav.unlink()
    print(m4a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
