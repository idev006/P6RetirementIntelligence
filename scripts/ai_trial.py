"""A small paid trial: does letting the AI choose between candidate FAQs answer questions the local rules cannot?

  ai_trial.py --questions QUESTIONS.jsonl --out FILE [--cap 1.0]     every case of a question file, with AI on
  ai_trial.py RESULTS_BEFORE.jsonl [RESULTS_BEFORE2.jsonl ...] --out data/sim4/trial.jsonl [--cases 50] [--cap 1.0]

Picks single-message cases that were NOT answered without AI (about 60% coverage cases, the rest everyday users), asks them again
with the configured models (ai.models, both must agree) on a COPY of the knowledge database, and writes what each said.
Money: a hard cap of --cap USD in this run (every call reserves its worst case first and stops at the cap), and the
amount OpenRouter reports for the key before and after is recorded. Only the question and the candidate FAQ questions are
sent (the pipeline's own privacy check runs first, messages with personal data never leave). The AI never writes answers.
"""

from __future__ import annotations

import json
import random
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ask_core import reply_record  # noqa: E402
from load_core import COPY, copy_database  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.adapters.openrouter import OpenRouterChooser, billed_this_month, load_api_key  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE, ai_policy, build_gateway  # noqa: E402
from p6ri.intelligence.consensus import ConsensusChooser  # noqa: E402


MODELS = ["deepseek/deepseek-v4.1-flash", "qwen/qwen3.8-flash"]  # the default ai.models, both must agree


class CapLedger:
    """Stops paid calls once the worst-case reservations of this run would pass the cap."""

    def __init__(self, cap_usd: float) -> None:
        self.cap, self.reserved, self.settled, self._n = cap_usd, 0.0, 0.0, 0
        self._held: dict[str, float] = {}
        self._lock = threading.Lock()

    def reserve(self, usd: float) -> str | None:
        with self._lock:
            if self.reserved + usd > self.cap:
                return None
            self.reserved += usd
            self._n += 1
            self._held[str(self._n)] = usd
            return str(self._n)

    def settle(self, reservation: str, usd: float) -> None:
        with self._lock:
            self.reserved += usd - self._held.pop(reservation, 0.0)  # the real cost replaces the worst case
            self.settled += usd

    def release(self, reservation: str) -> None:
        with self._lock:
            self.reserved -= self._held.pop(reservation, 0.0)


def pick(files: list[str], count: int, seed: int) -> list[dict]:
    """Single-message cases without an answer: three in five coverage questions (expect_faq), the rest everyday users."""
    coverage, everyday = [], []
    for path in files:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            case = json.loads(line)
            if len(case["turns"]) != 1 or case["replies"][0]["answers"] or case["replies"][0]["code"] in ("invalid_question", "personal_data"):
                continue
            if case["id"][0] in "EF":
                continue
            (coverage if case.get("expect_faq") and case["id"][0] == "C" else everyday if case["id"][0] in "AD" else []).append(case)
    rng = random.Random(seed)
    rng.shuffle(coverage)
    rng.shuffle(everyday)
    wanted = round(count * 0.6)
    chosen = coverage[:wanted] + everyday[: count - min(wanted, len(coverage))]
    return [{k: c[k] for k in ("id", "persona", "topic", "turns", "likely_covered", "expect_faq") if k in c} for c in chosen]


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default: argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    out, count, cap = Path(value("--out", "data/sim4/trial.jsonl")), int(value("--cases", 50)), float(value("--cap", 1.0))
    asked = value("--questions", "")  # run every case of this question file instead of picking unanswered ones
    files = [a for i, a in enumerate(argv) if a.endswith(".jsonl") and (i == 0 or argv[i - 1] not in ("--out", "--questions"))]
    if not (files or asked) or cap > 1.0:
        print(__doc__)
        return 2
    cases = ([json.loads(line) for line in Path(asked).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
             if asked else pick(files, count, 20261212))
    key = load_api_key(ROOT)
    before = billed_this_month(key)
    models = MODELS
    policy, ledger = ai_policy(), CapLedger(cap)
    choosers = [OpenRouterChooser(key, policy.approved(m), ledger, timeout=15.0) for m in models]
    chooser = ConsensusChooser(*choosers) if len(choosers) > 1 else choosers[0]
    base = KnowledgeBase(copy_database(ROOT / KNOWLEDGE_FILE, COPY))
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, chooser=chooser)
    stages = {r["faq_id"]: r["stage"] for r in base.listing()}
    results = []
    for case in cases:
        results.append({**case, "replies": [reply_record(gateway, f"trial-{case['id']}", turn, stages) for turn in case["turns"]]})
        if ledger.reserved >= cap:
            break
    after = billed_this_month(key)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
    summary = {"cases_run": len(results), "cap_usd": cap, "settled_usd_by_calls": round(ledger.settled, 6), "reserved_now_usd": round(ledger.reserved, 6),
               "billed_this_month_before": before, "billed_this_month_after": after, "billed_by_this_run": round(after - before, 6),
               "calls": [c.calls for c in choosers], "prompt_tokens": [c.prompt_tokens for c in choosers],
               "completion_tokens": [c.completion_tokens for c in choosers], "failures": [c.failures[:5] for c in choosers],
               "models": [c._model for c in choosers]}
    out.with_suffix(".summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
