"""The "contact the staff" web page, made from config/contact.json. Read on every visit, so editing the file is enough.

Only what the file says is shown: an entry's empty fields are left out, and an entry with no way to reach it
says that the details are still to be filled in.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

FIELDS = (("phone", "โทร"), ("hours", "เวลาทำการ"), ("place", "ที่ตั้ง"), ("email", "อีเมล"), ("website", "เว็บไซต์"))
WAITING = "รอหน่วยงานกรอกข้อมูล"

STYLE = """body{margin:0;font-family:'Bai Jamjuree',system-ui,sans-serif;background:#f1f5f9;color:#0f172a;line-height:1.6}
header{background:#14345c;color:#fff;padding:24px 20px}h1{margin:0;font-size:1.5rem}header p{margin:6px 0 0;opacity:.85}
main{max-width:640px;margin:0 auto;padding:16px}article{background:#fff;border-radius:14px;padding:16px 18px;margin-bottom:14px;box-shadow:0 1px 3px #0002}
h2{margin:0;font-size:1.15rem}.about{margin:4px 0 10px;color:#475569}dt{font-size:.85rem;color:#64748b}dd{margin:0 0 8px}
a.call{display:inline-block;background:#14345c;color:#fff;text-decoration:none;border-radius:10px;padding:10px 18px;margin:4px 6px 4px 0}
a{color:#14345c}.waiting{color:#b45309}footer{padding:8px 20px 28px;text-align:center;font-size:.85rem;color:#64748b}"""


def _digits(phone: str) -> str:
    return "".join(c for c in phone if c.isdigit() or c == "+")


def _entry(unit: dict) -> str:
    rows, calls = [], []
    for key, label in FIELDS:
        value = str(unit.get(key, "")).strip()
        if not value:
            continue
        shown = escape(value)
        if key == "website" and value.startswith("https://"):
            shown = f'<a href="{escape(value)}">{shown}</a>'
        elif key == "email":
            shown = f'<a href="mailto:{escape(value)}">{shown}</a>'
        rows.append(f"<dt>{label}</dt><dd>{shown}</dd>")
        if key == "phone":
            calls = [f'<a class="call" href="tel:{_digits(n)}">โทร {escape(n.strip())}</a>'
                     for n in value.split(",") if _digits(n)]
    reachable = any(str(unit.get(k, "")).strip() for k in ("phone", "place", "email", "website"))
    body = f"<dl>{''.join(rows)}</dl>{''.join(calls)}" if reachable else f'<p class="waiting">{WAITING}</p>'
    about = escape(str(unit.get("about", "")))
    return f'<article><h2>{escape(str(unit.get("name", "")))}</h2><p class="about">{about}</p>{body}</article>'


def render(data: dict) -> str:
    title = escape(str(data.get("title", "ติดต่อเจ้าหน้าที่")))
    return ('<!doctype html><html lang="th"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{title}</title><style>{STYLE}</style></head><body>'
            f'<header><h1>{title}</h1><p>{escape(str(data.get("note", "")))}</p></header><main>'
            f'{"".join(_entry(u) for u in data.get("units", []))}</main>'
            '<footer>อย่าส่งเลขบัตรประชาชนหรือเลขบัญชีให้ผู้ที่ติดต่อมาเอง</footer></body></html>')


def as_text(data: dict) -> str:
    """The same file as lines for a chat reply: each unit that can be called or looked up; '' when none can."""
    labels = dict(FIELDS)
    lines = []
    for unit in data.get("units", []):
        ways = [f"{labels[key]} {str(unit.get(key, '')).strip()}" for key in ("phone", "website")
                if str(unit.get(key, "")).strip()]
        if ways:
            lines.append(f"- {unit.get('name', '')} {' '.join(ways)}")
    return "\n".join([f"{data.get('title', 'ติดต่อเจ้าหน้าที่')}ได้ที่", *lines]) if lines else ""


def load(path: Path) -> bytes | None:
    """The page as bytes; None when there is no readable file."""
    try:
        return render(json.loads(path.read_text(encoding="utf-8"))).encode("utf-8")
    except (OSError, ValueError, AttributeError):
        return None
