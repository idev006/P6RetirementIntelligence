"""Make sample sounds with the free cloud voices so that people can listen and compare. Writes nothing into the audio
catalog and approves nothing.

  python scripts/google_voice_sample.py [--count 10] [--limit-chars 6000]
        [--google-voice th-TH-Chirp3-HD-Aoede] [--azure-voice th-TH-PremwadeeNeural]

Needs, in .env: GOOGLE_TTS_API_KEY and/or AZURE_SPEECH_KEY + AZURE_SPEECH_REGION (a service without them is skipped).
Texts are the system's fixed messages and the spoken versions written by experts, the same ones the Vachana job reads
(scripts/voice.py), so the voices can be heard on the same sentences.
For a blind test the files are named NN_A.m4a / NN_B.m4a ...; which service is which is written to KEY.txt (do not
show it to listeners). Characters sent are counted per service in data/voice/*_usage.json and stop at its limit.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from p6ri.adapters import speech_azure, speech_google  # noqa: E402
from p6ri.adapters.google_voices import DEFAULT_SAMPLE_VOICE  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.adapters.speech_common import QuotaReached, Usage  # noqa: E402
from p6ri.adapters.speech_text import Unspeakable  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402

AZURE_VOICE = "th-TH-PremwadeeNeural"


def pick(texts: list[str], count: int, budget: int) -> list[str]:
    """The shortest texts that fit the character budget, at most count of them."""
    chosen, spent = [], 0
    for text in sorted(dict.fromkeys(texts), key=len):
        if len(chosen) < count and spent + len(text) <= budget:
            chosen.append(text)
            spent += len(text)
    return chosen


def engines(root: Path, google_voice: str, azure_voice: str) -> list:
    found = []
    for build in (lambda: speech_google.GoogleSpeech(speech_google.load_api_key(root), google_voice,
                                                     Usage(root / "data/voice/google_usage.json", speech_google.MONTHLY_LIMIT)),
                  lambda: speech_azure.AzureSpeech(*speech_azure.load_credentials(root), azure_voice,
                                                   Usage(root / "data/voice/azure_usage.json", speech_azure.MONTHLY_LIMIT))):
        try:
            found.append(build())
        except RuntimeError as reason:  # no key configured
            print("skipped:", reason)
    return found


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default: argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    count, budget = int(value("--count", "10")), int(value("--limit-chars", "6000"))
    import voice as vachana_job  # the texts the other voice reads

    texts = pick(vachana_job.texts(KnowledgeBase(ROOT / KNOWLEDGE_FILE), "th_m_1"), count, budget)
    found = engines(ROOT, value("--google-voice", DEFAULT_SAMPLE_VOICE), value("--azure-voice", AZURE_VOICE))
    if not found:
        print("no cloud voice is configured: see .env.example")
        return 2
    out = ROOT / "data" / "voice" / "cloud_samples"
    letters = {engine.name: chr(65 + n) for n, engine in enumerate(random.sample(found, len(found)))}
    lines = []
    for number, text in enumerate(texts, 1):
        for engine in found:
            try:
                engine.synthesize(text, out / f"{number:02d}_{letters[engine.name]}.m4a")
            except (Unspeakable, QuotaReached) as reason:
                print(f"{number} {engine.name}: stopped: {reason}")
        lines.append(f"{number:02d}  {text}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "LIST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "KEY.txt").write_text("\n".join(f"{letter} = {name} ({next(e for e in found if e.name == name).voice})"
                                           for name, letter in sorted(letters.items(), key=lambda kv: kv[1])) + "\n", encoding="utf-8")
    for engine in found:
        print(f"{engine.name}: used this month {engine.usage.used()} of {engine.usage.limit} characters")
    print(f"Files in {out} (listen without opening KEY.txt)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
