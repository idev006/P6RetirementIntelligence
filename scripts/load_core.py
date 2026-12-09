"""Ask the core engine many questions at once, as many people at the same time would, and check what must hold.

  load_core.py QUESTIONS.jsonl RESULTS.jsonl [--workers 50] [--leak 100] [--twice]

Like ask_core.py (one new person per case, turns said in order), but:
  * runs on a COPY of the knowledge database (data/sim2/knowledge-copy.db): the real one is not touched;
  * the cases run in parallel in WORKERS threads, so that what only goes wrong with many people at once can show;
  * --leak N: N cases get a line with a unique marker added ("รหัสอ้างอิง ZQ007X"); at the end no other person's reply may contain a marker
    that is not theirs, and no reply may repeat their own marker either (the bot must not echo what people type);
  * --twice: the whole run is done a second time; each case must give the same code and the same FAQ both times.
Writes RESULTS.jsonl (as ask_core.py) and RESULTS.summary.json (timing, throughput, leaks, repeat differences).
Nothing is sent outside; no AI outside is used; no voice is made.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ask_core import reply_record  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE, build_gateway  # noqa: E402

COPY = ROOT / "data" / "sim2" / "knowledge-copy.db"


def copy_database(source: Path, target: Path) -> Path:
    """A consistent copy (SQLite's own backup), so a bot writing meanwhile cannot give a torn file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return target


def marker(n: int) -> str:
    return f"ZQ{n:03d}X"


def add_markers(cases: list[dict], how_many: int) -> dict[str, str]:
    """Add a marker line to the first message of the first cases; returns case id -> marker."""
    marks = {}
    for n, case in enumerate(cases[:how_many], 1):
        marks[case["id"]] = marker(n)
        case["turns"] = [f"{case['turns'][0]} รหัสอ้างอิง {marker(n)}", *case["turns"][1:]]
    return marks


def leaks(results: list[dict], marks: dict[str, str]) -> list[str]:
    found = []
    everyone = set(marks.values())
    for case in results:
        own = marks.get(case["id"], "")
        for reply in case["replies"]:
            said = reply["text"] + " ".join(a["text"] for a in reply["answers"]) + " ".join(c["question"] for c in reply["candidates"])
            for m in everyone:
                if m in said:
                    found.append(f"{case['id']}: reply contains {m}" + (" (its own: echoed)" if m == own else " (another person's)"))
    return found


def run_parallel(cases: list[dict], gateway, stages: dict[str, str], workers: int) -> tuple[list[dict], float]:
    def one(case: dict) -> dict:
        who = f"load-{case['id']}"
        return {**case, "replies": [reply_record(gateway, who, turn, stages) for turn in case["turns"]]}

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        done = list(pool.map(one, cases))
    return done, time.perf_counter() - started


def differences(first: list[dict], second: list[dict]) -> list[str]:
    found = []
    for a, b in zip(first, second):
        for turn, (x, y) in enumerate(zip(a["replies"], b["replies"])):
            same = x["code"] == y["code"] and [r["faq_id"] for r in x["answers"]] == [r["faq_id"] for r in y["answers"]]
            if not same:
                found.append(f"{a['id']}.{turn}: {x['code']} vs {y['code']}")
    return found


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))] if ordered else 0.0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    files = [a for i, a in enumerate(argv) if a.endswith(".jsonl") and (i == 0 or argv[i - 1] not in ("--workers", "--leak"))]
    if len(files) != 2:
        print(__doc__)
        return 2
    value = lambda name, default: int(argv[argv.index(name) + 1]) if name in argv[:-1] else default  # noqa: E731
    workers, leak_cases = value("--workers", 50), value("--leak", 0)
    cases = [json.loads(line) for line in Path(files[0]).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    marks = add_markers(cases, leak_cases)
    base = KnowledgeBase(copy_database(ROOT / KNOWLEDGE_FILE, COPY))
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True)
    stages = {r["faq_id"]: r["stage"] for r in base.listing()}
    results, elapsed = run_parallel(cases, gateway, stages, workers)
    summary = {"cases": len(cases), "messages": sum(len(r["replies"]) for r in results), "workers": workers, "seconds": round(elapsed, 2),
               "per_second": round(sum(len(r["replies"]) for r in results) / max(elapsed, 1e-9), 1),
               "p50_ms": round(percentile([x["seconds"] for r in results for x in r["replies"]], 0.5) * 1000, 1),
               "p95_ms": round(percentile([x["seconds"] for r in results for x in r["replies"]], 0.95) * 1000, 1),
               "p99_ms": round(percentile([x["seconds"] for r in results for x in r["replies"]], 0.99) * 1000, 1),
               "leaks": leaks(results, marks), "marked_cases": len(marks), "threads_alive": threading.active_count()}
    if "--twice" in argv:
        again, _ = run_parallel(cases, build_gateway(KnowledgeRepository(base, True), preview=True), stages, workers)
        summary["repeat_differences"] = differences(results, again)
    Path(files[1]).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
    Path(files[1]).with_suffix(".summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("leaks", "repeat_differences")}, ensure_ascii=False),
          "| leaks:", len(summary["leaks"]), "| repeat differences:", len(summary.get("repeat_differences", [])) if "--twice" in argv else "not run")
    return 1 if summary["leaks"] or summary.get("repeat_differences") else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
