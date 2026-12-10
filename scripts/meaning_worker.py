"""Ranks FAQs by meaning on request. Started by the bot with the search environment's Python:

  meaning_worker.py MODEL_FOLDER

One JSON line in, one JSON line out:
  {"index": [[faq_id, text], ...]}   -> {"indexed": n}      texts already seen are not computed again
  {"query": "...", "limit": 15}      -> {"ids": [...]}      best first
Nothing is written to disk and nothing leaves this computer.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from embed_model import Embedder  # noqa: E402


def main(argv: list[str]) -> int:
    sys.stdin.reconfigure(encoding="utf-8")
    answers = sys.stdout
    sys.stdout = sys.stderr  # libraries may print; the answer channel stays clean
    embedder = Embedder(Path(argv[0]))
    known: dict[str, np.ndarray] = {}
    owners: list[str] = []
    matrix = None
    for line in sys.stdin:
        try:
            request = json.loads(line)
            if "index" in request:
                for _, text in request["index"]:
                    if text not in known:
                        known[text] = embedder.one("passage: " + text)
                owners = [faq_id for faq_id, _ in request["index"]]
                matrix = np.vstack([known[text] for _, text in request["index"]]) if owners else None
                answer = {"indexed": len(owners)}
            else:
                ids = embedder.rank(request["query"], matrix, owners, int(request["limit"])) if owners else []
                answer = {"ids": ids}
        except Exception as error:  # report and keep serving
            answer = {"error": type(error).__name__}
        print(json.dumps(answer), file=answers, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
