"""Multi-turn POC: does the bot keep context? Uses the local knowledge database.

  poc_context.py [--holdout] [--ai] [--out FILE]

Sessions are durable (a temporary SQLite file), so "restart" rebuilds the whole system
mid-dialogue. --ai uses the configured OpenRouter models and spends credit.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.sqlite_store import Database, SqliteSessions  # noqa: E402
from p6ri.composition import (DATABASE_FILE, KNOWLEDGE_FILE, BangkokClock, budget_ledger,  # noqa: E402
                              build_chooser, build_gateway, open_knowledge)
from p6ri.adapters.openrouter import load_api_key  # noqa: E402
from p6ri.domain.config import DEFAULTS  # noqa: E402

DIALOGUES = ROOT / "docs" / "project" / "context_dialogues.json"
HOLDOUT = DIALOGUES.with_name("context_dialogues_holdout.json")


def matches(expected: str, reply: dict) -> bool:
    ids = [a["faq_id"] for a in reply["answers"]]
    if expected.startswith("code:"):
        return reply["code"] == expected[5:]
    if expected.startswith("refs:"):
        return ids == [expected[5:]] and not reply["answers"][0]["text"]
    return ids == expected.split("+") and bool(reply["answers"][0]["text"])


def summary(reply: dict) -> str:
    if reply["answers"]:
        return "+".join(a["faq_id"] for a in reply["answers"]) + ("" if reply["answers"][0]["text"]
                                                                  else " (หลักฐาน)")
    return reply["code"]


def run(ai: bool = False, source: Path = DIALOGUES) -> list[dict]:
    chooser = None
    if ai:
        chooser = build_chooser(",".join(DEFAULTS["ai.models"]),
                                load_api_key(ROOT), budget_ledger(Database(ROOT / DATABASE_FILE)))
    results = []
    for dialogue in json.loads(source.read_text(encoding="utf-8"))["dialogues"]:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            def start():
                sessions = SqliteSessions(Database(Path(folder) / "s.db"), BangkokClock())
                return build_gateway(open_knowledge(str(ROOT / KNOWLEDGE_FILE), preview=True),
                                     preview=True, sessions=sessions, chooser=chooser)

            gateway, turns = start(), []
            for user, message, expected in dialogue["turns"]:
                if user == "restart":
                    gateway = start()
                    turns.append({"user": user, "message": "(ระบบรีสตาร์ต)", "ok": None})
                    continue
                reply = gateway.chat(f"{dialogue['id']}-{user}", message)
                turns.append({"user": user, "message": message, "expected": expected,
                              "got": summary(reply), "ok": matches(expected, reply),
                              "wrong_answer": bool(reply["answers"]) and not matches(expected, reply)})
        results.append({**dialogue, "turns": turns})
    return results


def totals(results: list[dict]) -> tuple[int, int, int]:
    scored = [t for d in results for t in d["turns"] if t["ok"] is not None]
    return (sum(t["ok"] for t in scored), len(scored), sum(t["wrong_answer"] for t in scored))


def table(results: list[dict]) -> str:
    lines = []
    for d in results:
        lines += [f"\n### {d['id']} {d['title']}", "| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |", "|---|---|---|---|---|"]
        for number, t in enumerate(d["turns"], 1):
            if t["ok"] is None:
                lines.append(f"| {number} | {t['message']} | | | |")
                continue
            who = "" if t["user"] == "u" else "(อีกคน) "
            mark = "✓" if t["ok"] else ("**✗ ตอบผิดข้อ**" if t["wrong_answer"] else "✗")
            lines.append(f"| {number} | {who}{t['message']} | {t['expected']} | {t['got']} | {mark} |")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    results = run("--ai" in argv, HOLDOUT if "--holdout" in argv else DIALOGUES)
    ok, total, wrong = totals(results)
    text = f"ผ่าน {ok}/{total} รอบสนทนา, ตอบผิดข้อ {wrong}\n{table(results)}\n"
    if "--out" in argv:
        Path(argv[argv.index("--out") + 1]).write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
