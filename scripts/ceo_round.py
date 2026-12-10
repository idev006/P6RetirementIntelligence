"""Round 1 of docs/project/CEO_TEST_PLAN.md: ask each question, then try every button the bot offers (one tap).

  ceo_round.py QUESTIONS.jsonl RESULTS.jsonl [--cap 0.05] [--db ANOTHER_KNOWLEDGE.db]

Runs with the AI chooser on, on a COPY of the knowledge database, with the hard money cap of ai_trial.py. For a reply
without an answer, each offered button is tried by a new person who first asks the same question. A case that expects
a FAQ (expect_faq) is scored: "direct" (answered at once), "one_tap" (a button leads to it), "wrong" (another FAQ was
answered at once) or "miss".
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ask_core import reply_record  # noqa: E402


def answered(reply: dict) -> list[str]:
    return [a["faq_id"] for a in reply["answers"]]


def ask(gateway, case: dict, stages: dict[str, str]) -> dict:
    first = reply_record(gateway, f"ceo-{case['id']}", case["turns"][0], stages)
    taps = []
    if not first["answers"]:
        for n, (label, value) in enumerate(zip(first["choices"], first["values"])):
            who = f"ceo-{case['id']}-tap{n}"
            reply_record(gateway, who, case["turns"][0], stages)
            taps.append({"tap": label, **reply_record(gateway, who, value, stages)})
    return {**case, "first": first, "taps": taps}


def score(result: dict) -> str:
    wanted, first = result["expect_faq"], answered(result["first"])
    if wanted in first:
        return "direct"
    if first:
        return "wrong"
    return "one_tap" if any(wanted in answered(t) for t in result["taps"]) else "miss"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cap = float(argv[argv.index("--cap") + 1]) if "--cap" in argv else 0.05
    if len(argv) < 2 or cap > 0.2:
        print(__doc__)
        return 2
    from ai_trial import MODELS, CapLedger
    from load_core import COPY, copy_database
    from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository
    from p6ri.adapters.openrouter import OpenRouterChooser, load_api_key
    from p6ri.composition import KNOWLEDGE_FILE, ai_policy, build_gateway
    from p6ri.intelligence.consensus import ConsensusChooser

    key, policy, ledger = load_api_key(ROOT), ai_policy(), CapLedger(cap)
    chooser = ConsensusChooser(*[OpenRouterChooser(key, policy.approved(m), ledger, timeout=15.0) for m in MODELS])
    source = Path(argv[argv.index("--db") + 1]) if "--db" in argv else ROOT / KNOWLEDGE_FILE
    base = KnowledgeBase(copy_database(source, COPY))
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, chooser=chooser)
    stages = {r["faq_id"]: r["stage"] for r in base.listing()}
    cases = [json.loads(line) for line in Path(argv[0]).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    results = [ask(gateway, case, stages) for case in cases]
    Path(argv[1]).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
    scored = Counter(score(r) for r in results if r.get("expect_faq"))
    print(json.dumps({"cases": len(results), "scored": scored, "spent_usd": round(ledger.settled, 4)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
