"""Drive the core directly (no UI, no AI) with docs/project/scope_probes.json and POC data.

Each probe is a fresh conversation. Reports wrong scope decisions and replies that
leave the user with nothing to tap.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.openrouter import load_api_key  # noqa: E402
from p6ri.adapters.poc_file import PocFileRepository  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.composition import (DATABASE_FILE, budget_ledger, build_chooser,  # noqa: E402
                              build_gateway)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    probes = json.loads((ROOT / "docs" / "project" / "scope_probes.json").read_text("utf-8"))
    chooser = None
    if sys.argv[1:2] == ["--ai"]:  # spends OpenRouter credit
        ledger = budget_ledger(Database(ROOT / DATABASE_FILE))
        chooser = build_chooser(sys.argv[2], load_api_key(ROOT), ledger, timeout=20)
    gateway = build_gateway(PocFileRepository(ROOT / "data" / "poc" / "faq.json"), preview=True,
                            chooser=chooser)
    wrong: list[str] = []
    for side in ("in", "out"):
        counts: Counter = Counter()
        dead_ends = 0
        for number, text in enumerate(probes[side]):
            result = gateway.chat(f"{side}{number}", text)
            counts[result["code"] or result["kind"]] += 1
            # Answers (after confirming membership) are listed for a person to review.
            if result["code"] == "missing:gpf_member":
                result = gateway.chat(f"{side}{number}", "เป็น")
            for answer in result["answers"]:
                print(f"  answered: {text} -> {answer['faq_id']}")
            if not result["answers"] and not result["choices"]:
                dead_ends += 1
            if side == "in" and result["code"] == "out_of_scope":
                wrong.append(f"in-scope refused: {text}")
            if side == "out" and result["answers"]:
                wrong.append(f"out-of-scope answered: {text} -> {result['answers'][0]['faq_id']}")
        print(f"[{side}] n={len(probes[side])} {dict(counts)} dead_ends={dead_ends}")
    print("\n".join(wrong) or "no wrong scope decisions")
    if chooser:
        models = getattr(chooser, "members", (chooser,))
        print(f"cost_usd={sum(m.cost_usd for m in models):.5f} "
              f"calls={sum(m.calls for m in models)} "
              f"failures={sum(len(m.failures) for m in models)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
