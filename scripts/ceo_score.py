"""Score ceo_round.py results against an answer key, so that two versions of the bot are compared the same way.

  ceo_score.py KEY.jsonl RESULTS.jsonl [RESULTS2.jsonl ...]

KEY.jsonl: {"id": ..., "faq_ids": [every FAQ that answers it, may be empty]}. Prints, for each results file: answered
at once rightly / wrongly (an answer not in the key, including to a question the key has nothing for), and, of the
questions the key has an answer for, how many reach it at once or with one button.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def lines(path: str) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8-sig").splitlines() if x.strip()]


def score(key: dict[str, set[str]], results: list[dict]) -> dict:
    right, wrong, tapped, answerable = [], [], [], 0
    for r in results:
        wanted = key[r["id"]]
        answerable += bool(wanted)
        first = [a["faq_id"] for a in r["first"]["answers"]]
        if first:
            (right if wanted & set(first) else wrong).append(r["id"])
        elif any(wanted & {a["faq_id"] for a in t["answers"]} for t in r["taps"]):
            tapped.append(r["id"])
    return {"direct_right": right, "direct_wrong": wrong, "one_tap": tapped, "answerable": answerable}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) < 2:
        print(__doc__)
        return 2
    key = {x["id"]: set(x["faq_ids"]) for x in lines(argv[0])}
    for path in argv[1:]:
        s = score(key, lines(path))
        reached = len(s["direct_right"]) + len(s["one_tap"])
        print(f'{Path(path).name}: at once right {len(s["direct_right"])}, wrong {len(s["direct_wrong"])}; '
              f'reached within one tap {reached}/{s["answerable"]} ({100 * reached / max(s["answerable"], 1):.0f}%)')
        print("   wrong:", " ".join(s["direct_wrong"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
