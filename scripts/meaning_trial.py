"""Paid check before switching search by meaning on: the same questions with it off and on, with the AI chooser.

  meaning_trial.py [--paraphrases 120] [--cap 0.2]

Asks a fixed sample of other-wordings questions (data/sim4/paraphrase.jsonl, which say the FAQ they mean) and the
traps and off-subject messages (data/sim2/questions-EF.jsonl), twice: letters only, then with meaning.
Uses a copy of the knowledge database, a hard cost cap, and writes data/sim4/meaning-trial.json.
Passes only if more right answers, no more wrong ones, and no trap answered that was not answered before.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ai_trial import MODELS, CapLedger  # noqa: E402
from ask_core import reply_record  # noqa: E402
from load_core import COPY, copy_database  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.adapters.openrouter import OpenRouterChooser, load_api_key  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE, ai_policy, build_gateway, meaning_search  # noqa: E402
from p6ri.domain.theme import SYSTEM_ADMIN  # noqa: E402
from p6ri.intelligence.consensus import ConsensusChooser  # noqa: E402


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def score(results: list[dict]) -> dict:
    """right/wrong/offered count the questions that name an FAQ; answered_traps the others that got an FAQ answer."""
    found = {"right": 0, "wrong": 0, "offered_right": 0, "answered_traps": []}
    for case in results:
        reply = case["replies"][0]
        answered = [a["faq_id"] for a in reply["answers"]]
        wanted = case.get("expect_faq")
        if not wanted:
            if answered:
                found["answered_traps"].append(case["id"])
        elif wanted in answered:
            found["right"] += 1
        elif answered:
            found["wrong"] += 1
        elif wanted in [c.get("faq_id") for c in reply["candidates"]]:
            found["offered_right"] += 1
    return found


def verdict(off: dict, on: dict) -> list[str]:
    """Why it may not be switched on; empty means it passed."""
    problems = []
    if on["right"] <= off["right"]:
        problems.append("no more right answers")
    if on["wrong"] > off["wrong"]:
        problems.append("more wrong answers")
    if set(on["answered_traps"]) - set(off["answered_traps"]):
        problems.append("a trap or off-subject message is now answered")
    return problems


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default: argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    count, cap = int(value("--paraphrases", 120)), float(value("--cap", 0.2))
    if cap > 1.0:
        print(__doc__)
        return 2
    base = KnowledgeBase(copy_database(ROOT / KNOWLEDGE_FILE, COPY))
    repository = KnowledgeRepository(base, True)
    stages = {r["faq_id"]: r["stage"] for r in base.listing()}
    served = {e.faq_id for e in repository.entries()}
    paraphrases = [c for c in read(ROOT / "data" / "sim4" / "paraphrase.jsonl") if c.get("expect_faq") in served]
    random.Random(20261213).shuffle(paraphrases)
    cases = paraphrases[:count] + read(ROOT / "data" / "sim2" / "questions-EF.jsonl")
    meaning = meaning_search(ROOT, repository)
    meaning.prepare()
    if not meaning.wait(600):
        print("search by meaning did not start")
        return 1
    ledger, key, policy = CapLedger(cap), load_api_key(ROOT), ai_policy()
    runs = {}
    for name, extra in (("off", None), ("on", meaning)):
        chooser = ConsensusChooser(*(OpenRouterChooser(key, policy.approved(m), ledger, timeout=15.0) for m in MODELS))
        gateway = build_gateway(repository, preview=True, chooser=chooser, meaning=extra)
        if extra:
            changed = gateway.execute("config.set", {"retrieval.meaning": "true"}, role=SYSTEM_ADMIN)
            if changed["kind"] == "error" or "retrieval.meaning = true" not in gateway.execute("config.list")["text"]:
                print("could not switch it on for the trial:", changed["text"])
                return 1
        runs[name] = [{**c, "replies": [reply_record(gateway, f"{name}-{c['id']}", c["turns"][0], stages)]} for c in cases]
        failures = [f for m in chooser.members for f in m.failures]
        print(name, "done; calls that failed:", len(failures), sorted(set(failures))[:4], flush=True)
    meaning.close()
    off, on = score(runs["off"]), score(runs["on"])
    changed = sum(a["replies"][0]["code"] != b["replies"][0]["code"] for a, b in zip(runs["off"], runs["on"]))
    report = {"paraphrases": len(paraphrases[:count]), "traps_and_off_subject": len(cases) - len(paraphrases[:count]),
              "off": off, "on": on, "replies_that_changed": changed, "cost_usd": round(ledger.settled, 5),
              "problems": verdict(off, on)}
    out = ROOT / "data" / "sim4" / "meaning-trial.json"
    out.write_text(json.dumps({**report, "runs": runs}, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if not report["problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
