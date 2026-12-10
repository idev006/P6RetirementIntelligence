"""Ask the core engine what a person would ask, and write down everything it did. No AI outside, nothing is sent anywhere.

  ask_core.py QUESTIONS.jsonl RESULTS.jsonl

QUESTIONS.jsonl: one case per line, {"id": "S001", "persona": "...", "topic": "...", "turns": ["first message", "follow-up", ...]}
(extra keys are kept). Every case is a new person; the turns are said in order in the same conversation, as in LINE.
RESULTS.jsonl: the same case with "replies": one entry per turn: code, kind, the text said, the FAQ answered (id, stage, the
first 400 characters of the answer), the candidates the search found (id, score), the choices offered and the seconds taken.

It goes through the same gateway and CoreEngine as the bot, on the real knowledge database in preview mode (the test bot's mode).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE, build_gateway  # noqa: E402


def reply_record(gateway, who: str, text: str, stages: dict[str, str]) -> dict:
    started = time.perf_counter()
    reply = gateway.chat(who, text)
    seconds = round(time.perf_counter() - started, 4)
    return {"said": text, "code": reply["code"], "kind": reply["kind"], "text": reply["text"][:400],
            "answers": [{"faq_id": a.get("faq_id", ""), "stage": stages.get(a.get("faq_id", ""), ""), "text": str(a.get("text", ""))[:400]}
                        for a in reply["answers"]],
            "candidates": [{"faq_id": c["faq_id"], "score": c["score"], "question": c.get("question", "")[:80]} for c in reply.get("candidates", [])[:5]],
            "choices": [c.get("label", "") for c in reply.get("choices", [])][:6],
            "values": [c.get("value", "") for c in reply.get("choices", [])][:6],  # what pressing each button sends
            "seconds": seconds}


def run(cases: list[dict], gateway, stages: dict[str, str]) -> list[dict]:
    done = []
    for n, case in enumerate(cases, 1):
        who = f"ask-{case.get('id', n)}"  # a new person per case
        done.append({**case, "replies": [reply_record(gateway, who, turn, stages) for turn in case.get("turns", [])]})
    return done


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 2:
        print(__doc__)
        return 2
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True)
    stages = {r["faq_id"]: r["stage"] for r in base.listing()}
    cases = [json.loads(line) for line in Path(argv[0]).read_text(encoding="utf-8").splitlines() if line.strip()]
    results = run(cases, gateway, stages)
    Path(argv[1]).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
    print(f"asked {sum(len(r['replies']) for r in results)} messages in {len(results)} conversations -> {argv[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
