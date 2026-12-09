"""Make a few sample sounds with Google TTS so that a person can listen and compare. Writes nothing into the audio
catalog and approves nothing.

  python scripts/google_voice_sample.py [--voice th-TH-Chirp3-HD-Aoede] [--count 10] [--limit-chars 6000]

Needs GOOGLE_TTS_API_KEY in .env. Texts are the system's fixed messages and the spoken versions written by experts,
the same ones the Vachana job reads (scripts/voice.py), so the two voices can be heard on the same sentences.
Result: data/voice/google_samples/NN.m4a and LIST.txt (what each number says). The characters sent are counted in
data/voice/google_usage.json and stop at the monthly limit.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from p6ri.adapters.google_voices import DEFAULT_SAMPLE_VOICE  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.adapters.speech_google import GoogleSpeech, QuotaReached, Usage, load_api_key  # noqa: E402
from p6ri.adapters.speech_text import Unspeakable  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402


def pick(texts: list[str], count: int, budget: int) -> list[str]:
    """The first texts that fit the character budget, shortest sentences first within the count."""
    chosen, spent = [], 0
    for text in sorted(dict.fromkeys(texts), key=len):
        if len(chosen) < count and spent + len(text) <= budget:
            chosen.append(text)
            spent += len(text)
    return chosen


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default: argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    voice, count, budget = value("--voice", DEFAULT_SAMPLE_VOICE), int(value("--count", "10")), int(value("--limit-chars", "6000"))
    import voice as vachana_job  # the texts the other voice reads

    texts = vachana_job.texts(KnowledgeBase(ROOT / KNOWLEDGE_FILE), "th_m_1")
    out = ROOT / "data" / "voice" / "google_samples"
    speech = GoogleSpeech(load_api_key(ROOT), voice, Usage(ROOT / "data" / "voice" / "google_usage.json"))
    lines = []
    for number, text in enumerate(pick(texts, count, budget), 1):
        try:
            seconds = speech.synthesize(text, out / f"{number:02d}.m4a") / 1000
        except (Unspeakable, QuotaReached) as reason:
            print(f"{number}: stopped: {reason}")
            break
        lines.append(f"{number:02d}  {seconds:4.1f} s  {text}")
        print(lines[-1][:100])
    (out / "LIST.txt").write_text(f"voice: {voice}\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"used this month: {speech._usage.used()} characters. Files in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
