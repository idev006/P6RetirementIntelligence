"""RES-P-03: does what our ledger records equal what OpenRouter bills? SPENDS REAL CREDIT.

  reconcile_ai.py --cap 0.01

Makes a few classification calls with made-up questions, then compares how much the provider's
monthly figure and our ledger each grew. Run it only with the Owner's approval of the cap.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.openrouter import OpenRouterChooser, billed_this_month, load_api_key  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.composition import DATABASE_FILE, ai_policy, budget_ledger  # noqa: E402
from p6ri.domain.config import DEFAULTS  # noqa: E402
from p6ri.domain.messages import Candidate  # noqa: E402

RESULT = ROOT / "evidence" / "POC-COST" / "RECONCILIATION.json"
CANDIDATES = [Candidate(f"S-{n}", q, 0.5) for n, q in enumerate((
    "ยืมอุปกรณ์สำนักงานได้อย่างไร", "คืนอุปกรณ์ที่ยืมไปที่ไหน", "จองห้องประชุมล่วงหน้ากี่วัน",
    "ยกเลิกการจองห้องประชุมได้หรือไม่"), 1)]
QUESTIONS = ("อยากยืมของใช้", "เอาของไปคืนตรงไหน", "ต้องจองห้องก่อนนานไหม", "ยกเลิกห้องได้มั้ย",
             "อาหารกลางวันมีอะไร", "ห้อง", "ขอยืมโปรเจกเตอร์ต้องทำยังไง", "จองแล้วไม่ไปได้ไหม",
             "คืนช้ามีผลอะไร", "จองห้องประชุม")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cap", type=float, required=True, help="most USD this run may spend")
    cap = parser.parse_args(argv).cap
    key = load_api_key(ROOT)
    ledger = budget_ledger(Database(ROOT / DATABASE_FILE))
    policy = ai_policy()
    choosers = [OpenRouterChooser(key, policy.approved(m), ledger, timeout=30) for m in DEFAULTS["ai.models"]]
    billed_before, ours_before = billed_this_month(key), ledger.used()
    stopped = ""
    for question in QUESTIONS:
        for chooser in choosers:
            worst = chooser._spec.cost(len(json.dumps(chooser.request_body(question, CANDIDATES))), 200)
            if ledger.used() - ours_before + worst > cap:
                stopped = "stopped at the cap"
                break
            chooser.choose(question, CANDIDATES)
        if stopped:
            break
    ours = ledger.used() - ours_before
    billed, waited = 0.0, 0
    while waited <= 240:  # the provider's figure is updated with a delay
        billed = billed_this_month(key) - billed_before
        if abs(billed - ours) <= max(0.00002, ours * 0.02):
            break
        time.sleep(15)
        waited += 15
    result = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "cap_usd": cap, "note": stopped,
        "models": [c._model for c in choosers],
        "calls": sum(c.calls for c in choosers),
        "failures": [f for c in choosers for f in c.failures],
        "tokens_in": sum(c.prompt_tokens for c in choosers),
        "tokens_out": sum(c.completion_tokens for c in choosers),
        "reported_per_call_usd": round(sum(c.cost_usd for c in choosers), 8),
        "ledger_grew_usd": round(ours, 8), "provider_grew_usd": round(billed, 8),
        "difference_usd": round(billed - ours, 8), "waited_seconds": waited,
    }
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
