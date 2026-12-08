"""Evaluate the query pipeline on docs/project/poc_questions.json with the local POC data.

Writes data/poc/review.md (per question, contains document text, local only) and prints counts.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.openrouter import load_api_key  # noqa: E402
from p6ri.adapters.poc_file import PocFileRepository  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.composition import (DATABASE_FILE, budget_ledger, build_chooser,  # noqa: E402
                              build_gateway)

QUESTIONS = ROOT / "docs" / "project" / "poc_questions.json"
DATA = ROOT / "data" / "poc" / "faq.json"
COST_STOP_USD = 0.03  # per model run


def judge(expect: str, result: dict) -> str:
    """wrong_answer is the critical outcome; the rest are quality shortfalls."""
    kind = result["kind"]
    if kind == "answer":
        return "correct" if result["answers"][0]["faq_id"] == expect else "wrong_answer"
    if expect in ("abstain", "clarify"):
        return "correct" if kind == expect else f"safe_{kind}"
    offered = any(c["faq_id"] == expect for c in result["candidates"])
    return "asked_with_right_option" if kind == "clarify" and offered else "missed"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", nargs="*", default=["dev"])
    parser.add_argument("--ai", metavar="MODEL[,MODEL]", help="use OpenRouter (spends credit)")
    args = parser.parse_args()
    splits = args.split
    chooser = None
    if args.ai:  # test spending counts against the same monthly budget
        ledger = budget_ledger(Database(ROOT / DATABASE_FILE))
        chooser = build_chooser(args.ai, load_api_key(ROOT), ledger, timeout=30)
    models = getattr(chooser, "members", (chooser,)) if chooser else ()
    spent = lambda: sum(m.cost_usd for m in models)  # noqa: E731
    elapsed: list[float] = []
    gateway = build_gateway(PocFileRepository(DATA), preview=True, chooser=chooser)
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    review = ["# POC review (ยังไม่รับรอง ห้ามเผยแพร่)"]
    for split in splits:
        counts: Counter = Counter()
        answered = 0
        review += ["", f"## {split}"]
        for case in questions[split]:
            if spent() > COST_STOP_USD:
                raise SystemExit(f"stopped: cost {spent():.4f} USD exceeds the limit")
            started = time.perf_counter()
            # The questions assume a GPF member, so the membership follow-up is skipped.
            result = gateway.execute("ask", {"q": case["q"], "fact.gpf_member": "yes"})
            if "choose" in result["trace"]:
                elapsed.append(time.perf_counter() - started)
            verdict = judge(case["expect"], result)
            counts[verdict] += 1
            if case["expect"] not in ("abstain", "clarify") and result["kind"] == "answer":
                answered += 1  # counted here so each question is sent to the model once
            top = result["candidates"][0] if result["candidates"] else None
            got = result["answers"][0]["faq_id"] if result["answers"] else result["code"]
            line = (f"{verdict:24} {case['q']} | expect={case['expect']} got={got}"
                    + (f" score={top['score']:.2f}" if top else ""))
            if verdict != "correct":
                print(line)
            review += ["", f"### {line}"]
            if result["answers"]:
                review.append(result["answers"][0]["text"])
            elif result["text"]:
                review.append(result["text"])
        in_scope = [c for c in questions[split] if c["expect"] not in ("abstain", "clarify")]
        print(f"[{split}] n={len(questions[split])} {dict(counts)} "
              f"in-scope answered={answered}/{len(in_scope)}")
    if chooser:
        failures = Counter(f for m in models for f in m.failures)
        times = sorted(elapsed) or [0.0]
        print(f"model={args.ai} calls={sum(m.calls for m in models)} cost_usd={spent():.5f} "
              f"failures={dict(failures)} question_latency_s median={times[len(times) // 2]:.2f} "
              f"p95={times[int(0.95 * (len(times) - 1))]:.2f} max={times[-1]:.2f}")
    name = (f"review-{re.sub(r'[^a-z0-9.]+', '-', args.ai)}.md" if args.ai else "review.md")
    (DATA.parent / name).write_text("\n".join(review) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
