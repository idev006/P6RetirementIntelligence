"""Kanban for P6-RI: validate, move cards and render ssot/kanban.json (stdlib only)."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "ssot" / "kanban.json"
OUT_DIR = ROOT / "docs" / "project"
OWNERS = {"claude", "owner", "expert", "agency"}


def load(path: Path = BOARD) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def known_refs(root: Path = ROOT) -> set[str]:
    """IDs declared in the requirement and POC registers."""
    ids: set[str] = set()
    for name in ("requirements.yaml", "poc.yaml"):
        text = (root / "ssot" / name).read_text(encoding="utf-8")
        ids.update(re.findall(r"^\s*- id: (\S+)", text, re.MULTILINE))
    return ids


def check(board: dict, refs: set[str]) -> list[str]:
    errors: list[str] = []
    columns = {c["id"]: c for c in board["columns"]}
    milestones = {m["id"] for m in board["milestones"]}
    cards: dict[str, dict] = {}
    for card in board["cards"]:
        if card["id"] in cards:
            errors.append(f"{card['id']}: duplicate id")
        cards[card["id"]] = card

    for cid, card in cards.items():
        column = card["column"]
        if column not in columns:
            errors.append(f"{cid}: unknown column {column}")
        if card["milestone"] not in milestones:
            errors.append(f"{cid}: unknown milestone {card['milestone']}")
        if card["owner"] not in OWNERS:
            errors.append(f"{cid}: unknown owner {card['owner']}")
        errors += [f"{cid}: unknown ref {r}" for r in card.get("refs", []) if r not in refs]
        for dep in card.get("depends_on", []):
            if dep not in cards:
                errors.append(f"{cid}: unknown dependency {dep}")
            elif column in {"ready", "in_progress", "review", "done"} and cards[dep]["column"] != "done":
                errors.append(f"{cid}: in {column} but dependency {dep} is not done")
        if column == "blocked" and not card.get("blocked_reason"):
            errors.append(f"{cid}: blocked without blocked_reason")
        if column == "done" and not card.get("evidence"):
            errors.append(f"{cid}: done without evidence")

    for column in columns.values():
        count = sum(c["column"] == column["id"] for c in cards.values())
        if "wip" in column and count > column["wip"]:
            errors.append(f"{column['id']}: WIP {count} exceeds limit {column['wip']}")

    covered = {r for c in cards.values() for r in c.get("refs", [])}
    pocs = sorted(r for r in refs if re.fullmatch(r"P\d\d", r))  # not PT-xx subtests
    errors += [f"{p}: no card covers this POC" for p in pocs if p not in covered]
    return errors


def move(board: dict, card_id: str, column: str, today: str,
         reason: str | None = None, evidence: str | None = None) -> None:
    card = next((c for c in board["cards"] if c["id"] == card_id), None)
    if card is None:
        raise ValueError(f"unknown card {card_id}")
    card["column"] = column
    card.pop("blocked_reason", None)
    if column == "blocked" and reason:
        card["blocked_reason"] = reason
    if evidence:
        card["evidence"] = evidence
    if column == "in_progress":
        card.setdefault("started", today)
    if column == "done":
        card["done"] = today
    else:
        card.pop("done", None)


def save(board: dict, path: Path = BOARD) -> None:
    """Write one card per line so Git diffs stay readable."""
    def line(value: object) -> str:
        return json.dumps(value, ensure_ascii=False)

    parts = [f'  "version": {line(board["version"])}']
    for key in ("columns", "milestones", "cards"):
        rows = ",\n".join(f"    {line(item)}" for item in board[key])
        parts.append(f'  "{key}": [\n{rows}\n  ]')
    path.write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8", newline="\n")


def sorted_cards(board: dict, column: str) -> list[dict]:
    cards = [c for c in board["cards"] if c["column"] == column]
    return sorted(cards, key=lambda c: (c["milestone"], c["priority"], c["id"]))


def progress(board: dict) -> list[tuple[dict, int, int]]:
    result = []
    for milestone in board["milestones"]:
        cards = [c for c in board["cards"] if c["milestone"] == milestone["id"]]
        done = sum(c["column"] == "done" for c in cards)
        result.append((milestone, done, len(cards)))
    return result


def owner_queue(board: dict) -> list[dict]:
    """Cards waiting on the Owner that can be acted on now."""
    return [c for c in board["cards"]
            if c["owner"] == "owner" and c["column"] in {"ready", "review"}]


def render_markdown(board: dict) -> str:
    out = ["# P6-RI Kanban", "", "> สร้างจาก `ssot/kanban.json` โดย `scripts/kanban.py render` ห้ามแก้ด้วยมือ", "",
           "## ความคืบหน้า", "", "| Milestone | เป้าวันที่ (เสนอ) | Done |", "|---|---|---|"]
    out += [f"| {m['id']} {m['name']} | {m['target']} | {done}/{total} |"
            for m, done, total in progress(board)]
    out += ["", "## รอ Owner ตัดสินใจ", ""]
    out += [f"- {c['id']} {c['title']}" for c in owner_queue(board)] or ["- ไม่มี"]
    for column in board["columns"]:
        cards = sorted_cards(board, column["id"])
        limit = f"/{column['wip']}" if "wip" in column else ""
        out += ["", f"## {column['name']} ({len(cards)}{limit})", ""]
        if not cards:
            out.append("_ว่าง_")
            continue
        out += ["| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |", "|---|---|---|---|---|---|"]
        for c in cards:
            title = c["title"]
            if c.get("blocked_reason"):
                title += f" — ติด: {c['blocked_reason']}"
            deps = ", ".join(c.get("depends_on", [])) or "-"
            out.append(f"| {c['id']} | {title} | {c['milestone']} | {c['priority']} | {c['owner']} | {deps} |")
    return "\n".join(out) + "\n"


STYLE = """
:root{--bg:#f4f5f7;--col:#e9ebef;--card:#fff;--text:#1c2430;--muted:#5b6575;--accent:#1f5fbf}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--col:#1d2128;--card:#272d36;--text:#e6e9ee;--muted:#9aa5b5;--accent:#7fb0ff}}
body{margin:0;padding:16px;background:var(--bg);color:var(--text);font:15px/1.5 "Leelawadee UI",Tahoma,sans-serif}
h1{font-size:22px;margin:0 0 12px}
.milestones,.board{display:flex;gap:12px;overflow-x:auto;padding-bottom:12px;align-items:flex-start}
.ms{background:var(--card);border-radius:8px;padding:8px 12px;min-width:150px}
.col{background:var(--col);border-radius:10px;padding:8px;flex:1 0 220px}
.col h2{font-size:14px;margin:4px 4px 8px}
.card{background:var(--card);border-radius:8px;padding:8px 10px;margin-bottom:8px;border-left:4px solid var(--muted)}
.card.P1{border-left-color:var(--accent)}
.meta,.ms small{color:var(--muted);font-size:12px;display:block}
progress{width:100%}
"""


def render_html(board: dict) -> str:
    esc = html.escape
    milestones = "".join(
        f'<div class="ms"><b>{m["id"]}</b> {esc(m["name"])}<small>{m["target"]} · {done}/{total}</small>'
        f'<progress value="{done}" max="{total or 1}"></progress></div>'
        for m, done, total in progress(board))
    columns = []
    for column in board["columns"]:
        cards = sorted_cards(board, column["id"])
        limit = f"/{column['wip']}" if "wip" in column else ""
        items = "".join(
            f'<div class="card {c["priority"]}">{esc(c["title"])}'
            f'<span class="meta">{c["id"]} · {c["milestone"]} · {c["priority"]} · {c["owner"]}</span>'
            + (f'<span class="meta">ติด: {esc(c["blocked_reason"])}</span>' if c.get("blocked_reason") else "")
            + "</div>"
            for c in cards)
        columns.append(f'<section class="col"><h2>{esc(column["name"])} ({len(cards)}{limit})</h2>{items}</section>')
    return ('<!doctype html><html lang="th"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>P6-RI Kanban</title><style>{STYLE}</style></head><body><h1>P6-RI Kanban</h1>"
            f'<div class="milestones">{milestones}</div><div class="board">{"".join(columns)}</div></body></html>\n')


def render(board: dict, out_dir: Path = OUT_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "KANBAN.md").write_text(render_markdown(board), encoding="utf-8", newline="\n")
    (out_dir / "board.html").write_text(render_html(board), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    sub.add_parser("render")
    mover = sub.add_parser("move")
    mover.add_argument("card")
    mover.add_argument("column")
    mover.add_argument("--reason")
    mover.add_argument("--evidence")
    args = parser.parse_args(argv)

    board = load()
    if args.command == "move":
        try:
            move(board, args.card, args.column, dt.date.today().isoformat(), args.reason, args.evidence)
        except ValueError as exc:
            print(exc)
            return 1
    errors = check(board, known_refs())
    if errors:
        print("\n".join(errors))
        return 1
    if args.command == "move":
        save(board)
    if args.command != "check":
        render(board)
    print(f"OK: {len(board['cards'])} cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
