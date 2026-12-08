"""Makes audio on request. Started by the bot with the voice environment's Python:

  speech_worker.py MODELS_FOLDER CLIPS_FOLDER
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.speech_text import Unspeakable  # noqa: E402
from p6ri.adapters.speech_vachana import VachanaSpeech  # noqa: E402


def main(argv: list[str]) -> int:
    sys.stdin.reconfigure(encoding="utf-8")
    answers = sys.stdout
    sys.stdout = sys.stderr  # libraries may print; the answer channel stays clean
    answers.reconfigure(encoding="utf-8")
    speakers: dict[str, VachanaSpeech] = {}
    for line in sys.stdin:
        try:
            request = json.loads(line)
            voice = request["voice"]
            speaker = speakers.setdefault(voice, VachanaSpeech(voice, Path(argv[0]), Path(argv[1])))
            answer = {"ms": speaker.synthesize(request["text"], Path(request["target"]))}
        except Unspeakable as reason:
            answer = {"unspeakable": str(reason)}
        except Exception as error:  # report and keep serving
            answer = {"error": f"{type(error).__name__}: {error}"}
        print(json.dumps(answer), file=answers, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
