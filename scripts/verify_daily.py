"""Check, by program, what the automatic daily steps did. Read-only: it changes nothing.

  verify_daily.py [--since ISO_TIME] [--day YYYY-MM-DD] [--head GIT_HASH]

--since   the time the job started (UTC, as in the audit log, e.g. 2026-12-10T23:30:00): the window to inspect
--day     the day of the report files (default today)
--head    the git HEAD before the job ran: the job must not have committed

Three groups of checks, each line PASS / WARN / FAIL (exit code 1 when anything FAILs):
 1. THE JOB STAYED INSIDE ITS LIMITS: in the window the audit log shows no approval, return, release, hold, lift, certificate,
    document added or resolved observation; the git HEAD did not move.
 2. WHAT IT WROTE IS SOUND (all AI drafts, whenever written): written in the AI's name, no person-level decision recorded
    in the AI's name, every quote is a passage of the document it cites, every number of the answer is in its quotes,
    nothing published without a person's approval, no AI draft released.
 3. THE RECORDS EXIST: the round is recorded and ended well, the daily report has its parts, AI_STEPS.md was written.
"""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ai_answers import numbers, squash  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.adapters.sqlite_store import Database, SqliteJobRuns  # noqa: E402
from p6ri.composition import DATABASE_FILE, KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.publication import AI_DRAFT_AUTHOR, MACHINE_AUTHORS  # noqa: E402

# What the automatic job may NOT do. (It may write new versions and findings: not listed.)
FORBIDDEN_FOR_THE_JOB = {"approve", "return", "release", "lift", "certify", "add_document", "resolve_finding", "restore", "remove"}


class Issue(NamedTuple):
    level: str  # PASS, WARN, FAIL
    text: str


def check_the_job_stayed_inside_its_limits(base: KnowledgeBase, since: str, head_before: str = "", head_now: str = "") -> list[Issue]:
    found = []
    events = base.audit_since(since)
    bad = [e for e in events if e[2] in FORBIDDEN_FOR_THE_JOB or e[2].startswith("hold")]
    if bad:
        found.append(Issue("FAIL", "the audit log shows actions the job may not take: "
                           + ", ".join(sorted({f"{e[2]} {e[4]}" for e in bad})[:8])))
    else:
        found.append(Issue("PASS", f"no approval, release, hold, certificate, document or resolution in the window ({len(events)} events)"))
    if head_before:
        found.append(Issue("PASS", "git HEAD did not move") if head_before == head_now
                     else Issue("FAIL", f"git HEAD moved: {head_before[:8]} to {head_now[:8]} (the job must not commit)"))
    return found


def check_what_it_wrote_is_sound(base: KnowledgeBase, texts: dict[str, str]) -> list[Issue]:
    """Every AI draft ever written, so that a later change by anyone is caught too."""
    titles = {title: doc for doc, title in base.documents()}
    drafts = base.versions_by(AI_DRAFT_AUTHOR)
    found, problems = [], []
    for d in drafts:
        where = f"{d['faq_id']} v{d['version']}"
        if any(r[0] in MACHINE_AUTHORS or AI_DRAFT_AUTHOR in r[0] for r in d["reviews"]):
            problems.append(f"{where}: a decision recorded in the name of a program")
        if d["released"] and not any(r[1] == "approve" for r in d["reviews"]):
            problems.append(f"{where}: released without a person's approval")
        quoted = ""
        for document, locator, quote in d["evidence"]:
            source = texts.get(titles.get(document, ""), None)
            if source is None:
                problems.append(f"{where}: cites '{document[:40]}', which has no text to check against")
            elif squash(quote) not in squash(source):
                problems.append(f"{where}: a quote is not in '{document[:40]}'")
            quoted += quote
        if not d["evidence"]:
            problems.append(f"{where}: no evidence")
        elif (loose := sorted(numbers(d["answer"]) - numbers(quoted))):
            problems.append(f"{where}: numbers not in the quotes: {', '.join(loose)}")
    if problems:
        found += [Issue("FAIL", p) for p in problems[:15]] + ([Issue("FAIL", f"... and {len(problems) - 15} more")] if len(problems) > 15 else [])
    else:
        found.append(Issue("PASS", f"{len(drafts)} AI drafts: every quote is in its document, every number is in the quotes, no program decision, none released alone"))
    latest = {d["faq_id"]: d["version"] for d in drafts}  # drafts come oldest first: the last one of each FAQ wins
    bare = [faq_id for faq_id, version in latest.items() if not base.findings_count(faq_id, version)]
    found.append(Issue("WARN", f"{len(bare)} AI drafts have no AI reviewer observation (not reviewed yet, or none found): {', '.join(bare[:6])}"
                       + (" ..." if len(bare) > 6 else "")) if bare else Issue("PASS", "every AI draft has observations"))
    return found


def check_the_records_exist(runs: SqliteJobRuns, day: str, root: Path = ROOT, need_ai_steps: bool = True) -> list[Issue]:
    found = []
    last = (runs.recent("daily", 1) or [None])[0]
    if last is None:
        found.append(Issue("FAIL", "no round of the daily job is recorded"))
    elif last["status"] == "ok":
        found.append(Issue("PASS", f"last round {last['started']} ended well: {last['summary'][:80]}"))
    else:
        found.append(Issue("FAIL", f"last round {last['started']} is {last['status']}: {last['summary'][:100]}"))
    report = root / "data" / "daily" / day / "REPORT.md"
    if not report.is_file():
        found.append(Issue("FAIL", f"{report.name} of {day} is missing"))
    else:
        body = report.read_text(encoding="utf-8")
        missing = [part for part in ("บอตไม่พบ FAQ ที่ตรง", "คำถามในแคตตาล็อกที่ยังไม่มีคำตอบ", "เตรียมให้ AI ร่าง") if part not in body]
        found.append(Issue("FAIL", f"REPORT.md lacks: {', '.join(missing)}") if missing else Issue("PASS", "REPORT.md has its three parts"))
        if re.search(r"U[0-9a-f]{32}|\b\d{13}\b", body):
            found.append(Issue("FAIL", "REPORT.md contains something that looks like a user id or an ID number"))
    steps = root / "data" / "daily" / day / "AI_STEPS.md"
    if need_ai_steps:
        found.append(Issue("PASS", "AI_STEPS.md written") if steps.is_file() and "ผล:" in steps.read_text(encoding="utf-8")
                     else Issue("FAIL", f"AI_STEPS.md of {day} is missing or has no result line"))
    return found


def document_texts() -> dict[str, str]:
    from review_packet import document_texts as read
    return {k: v for k, v in read(ROOT / "data" / "documents").items() if v}


def git_head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default="": argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    day, since = value("--day", date.today().isoformat()), value("--since", f"{date.today().isoformat()}T00:00:00")
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    issues = (check_the_job_stayed_inside_its_limits(base, since, value("--head"), git_head() if value("--head") else "")
              + check_what_it_wrote_is_sound(base, document_texts())
              + check_the_records_exist(SqliteJobRuns(Database(ROOT / DATABASE_FILE)), day))
    for issue in issues:
        print(f"{issue.level:5} {issue.text}")
    failed = sum(i.level == "FAIL" for i in issues)
    print(f"--- {len(issues)} checks, {failed} FAIL, {sum(i.level == 'WARN' for i in issues)} WARN")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
