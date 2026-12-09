"""Keep the AI reviewer's observations in the knowledge database, where the review queue shows them (D-19).

  import_findings.py --json FILE [--source TEXT]    FILE = the reviewer's JSON report: {"findings": [{faq_id, severity, type, problem, look_at}, ...]}
  import_findings.py --report FILE.md               the staff report (docs/knowledge/AI_REVIEW_*.md): its high and medium tables

Each observation is kept on the version of the FAQ that exists now (the one that was reviewed). The same observation is not
kept twice, so running a file again adds nothing. Nothing is held or approved here: the observations only tell the person who
reviews what to look at, and the engine asks for an answer to every high one before an AI draft can be approved.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402

CODE = re.compile(r"^\*{0,2}([A-Z]\d{2}-\d{3})\*{0,2}$")


def from_report(markdown: str) -> list[dict]:
    """The rows of the tables under a heading that says high or medium (the low ones are grouped, not per FAQ)."""
    found, severity = [], ""
    for line in markdown.splitlines():
        if line.startswith("#"):
            severity = "high" if "high" in line else "medium" if "medium" in line else ""
        elif severity and line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and (match := CODE.match(cells[0])):
                found.append({"faq_id": match.group(1), "severity": severity, "type": "", "problem": cells[1],
                              "look_at": cells[2] if len(cells) > 2 else ""})
    return found


def keep(base: KnowledgeBase, findings: list[dict], source: str) -> tuple[int, list[str]]:
    """(observations added, faq ids that have no version to attach them to)."""
    added, missing = 0, []
    for faq_id in dict.fromkeys(f["faq_id"] for f in findings):
        current = base.current(faq_id, preview=True)
        if current is None:
            missing.append(faq_id)
            continue
        added += base.add_findings(faq_id, current.version, [f for f in findings if f["faq_id"] == faq_id], source)
    return added, missing


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default="": argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    if value("--json"):
        findings = json.loads(Path(value("--json")).read_text(encoding="utf-8"))["findings"]
    elif value("--report"):
        findings = from_report(Path(value("--report")).read_text(encoding="utf-8"))
    else:
        print(__doc__)
        return 2
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    added, missing = keep(base, findings, value("--source", "faq-reviewer"))
    print(f"read {len(findings)} observations, added {added}; no version for: {', '.join(missing) or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
