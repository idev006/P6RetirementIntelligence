"""Make audio ahead of time and let a person approve it. Run with the voice environment:

  .venv-voice/Scripts/python.exe scripts/voice.py generate           make missing files
  .venv-voice/Scripts/python.exe scripts/voice.py review             one file to listen to
  .venv-voice/Scripts/python.exe scripts/voice.py approve --by NAME  all pending (or add numbers)
  .venv-voice/Scripts/python.exe scripts/voice.py reject N --by NAME
  .venv-voice/Scripts/python.exe scripts/voice.py status

Add --voice th_f_1 to prepare another voice; the default is the one in the configuration.
The administrator switches voices with: config.set voice.name=th_f_1

Texts: the system's fixed messages, questions the FAQs ask back, and spoken versions written
by experts. An answer without a spoken version gets no audio.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.audio_catalog import AudioCatalog  # noqa: E402
from p6ri.adapters.config_store import SqliteConfigStore  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.adapters.speech_common import QuotaReached, Usage  # noqa: E402
from p6ri.adapters.speech_google import MONTHLY_LIMIT, GoogleSpeech, load_api_key  # noqa: E402
from p6ri.adapters.speech_text import Unspeakable  # noqa: E402
from p6ri.adapters.speech_vachana import VachanaSpeech  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.application.config_service import ConfigService  # noqa: E402
from p6ri.composition import (AUDIO_FOLDER, DATABASE_FILE, KNOWLEDGE_FILE, ai_policy,  # noqa: E402
                              build_gateway)
from p6ri.domain.voices import CLOUD_VOICES, PARTICLE, VOICES, is_cloud, particle  # noqa: E402
from p6ri.orchestration.conversation import TEXT  # noqa: E402
from p6ri.presentation.view import spoken_of  # noqa: E402


def configured_voice() -> str:
    settings = ConfigService(SqliteConfigStore(Database(ROOT / DATABASE_FILE)), ai_policy().models)
    return settings.snapshot()[1]["voice.name"]


def speech_for(voice: str):
    """The engine that makes this voice. A cloud voice stops at its monthly limit (below the free allowance)."""
    if is_cloud(voice):
        usage = Usage(ROOT / "data" / "voice" / "google_usage.json", MONTHLY_LIMIT)
        return GoogleSpeech(load_api_key(ROOT), CLOUD_VOICES[voice], usage)
    return VachanaSpeech(voice, ROOT / "data" / "voice" / "vachana", ROOT / "data" / "voice" / "clips")


def texts(base: KnowledgeBase, voice: str) -> list[str]:
    found = [t.replace(PARTICLE, particle(voice)) for t in TEXT.values()]
    gateway = build_gateway(KnowledgeRepository(base, preview=True), preview=True)
    for opening in ("สวัสดี", "ช่วยด้วย"):
        reply = gateway.chat("voice-job", opening)["text"]  # built with the default voice's word
        found.append(reply.replace("ครับ", particle(voice)))
    for item in base.review_items():
        faq = base.current(item["faq_id"], preview=True)
        if faq is None:
            continue
        found += [c.question for c in faq.conditions]
        if faq.spoken:
            found.append(spoken_of(faq.spoken, unverified=faq.status != "published"))
    return list(dict.fromkeys(t for t in found if t.strip()))


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    catalog = AudioCatalog(ROOT / KNOWLEDGE_FILE, ROOT / AUDIO_FOLDER)
    voice = argv[argv.index("--voice") + 1] if "--voice" in argv[:-1] else configured_voice()
    if voice not in VOICES:
        print(f"unknown voice {voice}; choose from {', '.join(VOICES)}")
        return 2
    speech = speech_for(voice)
    command = argv[0] if argv else ""
    by = argv[argv.index("--by") + 1] if "--by" in argv[:-1] else ""
    pending = catalog.pending(voice)
    numbers = [int(a) for a in argv[1:] if a.isdigit()]
    if command == "generate":
        made, refused = 0, []
        for text in texts(base, voice):
            try:
                if not catalog.exists(catalog.key(text, voice)):
                    catalog.add(text, voice, speech.synthesize(text, catalog.path_for(text, voice)))
                    made += 1
            except Unspeakable as reason:
                refused.append(f"{text[:60]!r}: {reason}")
            except QuotaReached as reason:  # never goes past the free allowance
                refused.append(f"stopped: {reason}")
                break
        print(f"{voice}: made {made}, refused {len(refused)}, waiting for approval "
              f"{len(catalog.pending(voice))}")
        print(*refused, sep="\n")
    elif command == "review":
        with tempfile.TemporaryDirectory() as folder:
            parts = []
            for number, (key, text) in enumerate(pending, 1):
                label = Path(folder) / f"n{number}.m4a"
                speech.synthesize(f"ลำดับที่ {number}", label)
                parts += [label, ROOT / AUDIO_FOLDER / f"{key}.m4a"]
                print(f"{number}. {text.splitlines()[0][:90]}")
            listing = Path(folder) / "list.txt"
            listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
            target = ROOT / AUDIO_FOLDER / "REVIEW.m4a"
            if parts:
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                                "-i", str(listing), "-c:a", "aac", "-b:a", "64k", str(target)],
                               check=True)
                print(target)
    elif command == "status":
        for name, (label, _) in VOICES.items():
            marker = "*" if name == configured_voice() else " "
            print(f"{marker} {name} {label}: approved {catalog.approved_count(name)}, "
                  f"waiting {len(catalog.pending(name))}")
    elif command == "approve" and by:
        keys = [k for n, (k, _) in enumerate(pending, 1) if not numbers or n in numbers]
        base.backup("before-audio-approval")
        print(f"approved {catalog.approve(keys, by)}")
    elif command == "reject" and by and numbers:
        for number in numbers:
            catalog.reject(pending[number - 1][0], by)
        print(f"rejected {len(numbers)}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
