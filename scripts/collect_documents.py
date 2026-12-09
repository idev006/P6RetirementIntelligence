"""Collect legal documents from official web pages, check them, and write a manifest for people to review.

  collect_documents.py fetch  [--sources FILE] [--only 01a,07a] [--out DIR] [--trusted go.th,gpf.or.th]

Three kinds of source (column `kind`):
  pdf / html   one document.
  hub          a page that links to many documents (an index of regulations): every PDF link is listed in
               <id>-links.csv; only those whose text matches the row's `follow` pattern are downloaded, at most
               `max` (default 20). Without `follow` nothing is downloaded: the list is for a person to choose from.
  faq          a Comptroller General's Department FAQ page (P_FAQs_*.html): every question and its answer, read
               from the site's own detail service, into <id>.csv and <id>.txt (question / answer blocks).
  collect_documents.py ingest DIR [--sources FILE]     files saved by hand from a browser: same checks, same manifest

Sources are listed in docs/knowledge/document_sources.csv (id, title, url, kind, faq, source_kind, allow, note).
What it does, and does not do:
  - Only hosts under the trusted suffixes (default go.th and gpf.or.th) are fetched; a redirect to any
    other host is refused. A row marked allow=approved is a person's explicit exception; allow=no is skipped.
  - It identifies itself honestly (no browser disguise). A refusal (403, 429, a login page) is reported,
    never worked around: the person opens that page in a browser and saves it, then runs `ingest`.
  - robots.txt is honoured; a request is made at most twice; a pause between requests; 15 MB at most.
  - Every file is checked: it must really be a PDF or a web page, the Thai in its text must be readable,
    and its SHA-256 is recorded. Nothing downloaded is executed or imported; PDFs are read in the
    separate PDF environment. Nothing is uploaded anywhere, nothing is added to the knowledge base.
  - Each run writes into a new folder (data/downloads/collect/<time>/): files, text, manifest.csv, REPORT.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import html
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.domain import documents as rules  # noqa: E402

SOURCES = ROOT / "docs" / "knowledge" / "document_sources.csv"
OUTPUT = ROOT / "data" / "downloads" / "collect"
TRUSTED = ("go.th", "gpf.or.th")
AGENT = "P6RI-document-collector/1.0 (research for a retirement-welfare FAQ)"
MAX_BYTES = 15_000_000
HUB_MAX = 20
FAQ_PAGES_MAX = 30
FAQ_PER_PAGE = 100
DETAIL = "/cs/internet/internet/services/getNewsDetail.html"
SPLIT_AM = 3  # this many split "sara am" (nikhahit + aa) means the PDF's font was copied badly, and other letters are likely wrong too
THAI_MIN = 300  # a Thai legal text has at least this many Thai letters, and
THAI_SHARE = 0.3  # at least this share of its characters
TIMEOUT = 30
TRIES = 2
DELAY = 2.0
MANIFEST = ["id", "ชื่อไฟล์", "ชื่อตามทะเบียน", "หน่วยงาน (โฮสต์)", "ชนิดแหล่ง", "URL", "URL ปลายทาง", "วันที่เก็บ",
            "sha256", "ขนาด (ไบต์)", "ชนิดไฟล์", "สถานะ", "ข้อสังเกต", "FAQ ที่รอ"]
LABELS = {
    "OK": "ได้ไฟล์ ข้อความอ่านได้",
    "TEXT_PROBLEM": "ได้ไฟล์ แต่ข้อความมีปัญหา",
    "NO_TEXT": "ได้ไฟล์ ยังแปลงข้อความไม่ได้",
    "BLOCKED": "เว็บไม่ให้โปรแกรมดาวน์โหลด ให้เปิดด้วยเบราว์เซอร์แล้วบันทึกเอง",
    "NOT_FOUND": "ไม่พบหน้านี้แล้ว",
    "UNREACHABLE": "เชื่อมต่อไม่ได้",
    "HTTP_ERROR": "เว็บตอบข้อผิดพลาด",
    "REFUSED_HOST": "ไม่ใช่เว็บที่ไว้ใจ (หรือเปลี่ยนเส้นทางไปเว็บอื่น)",
    "NOT_ALLOWED": "ทะเบียนระบุไม่ให้ดาวน์โหลด (allow=no)",
    "ROBOTS": "เว็บไม่อนุญาตตาม robots.txt",
    "TOO_LARGE": "ไฟล์ใหญ่เกิน 15 MB",
    "BAD_TYPE": "ไม่ใช่ไฟล์ที่ควรเป็น (อาจเป็นหน้าเข้าสู่ระบบหรือหน้าแจ้งข้อผิดพลาด)",
    "EMPTY": "ไม่พบรายการในหน้านี้",
}
RETRY_CODES = (500, 502, 503, 504)
BLOCK_CODES = (401, 403, 429)
_SPACE = re.compile(r"[ \t ]+")


def clean_url(url: str) -> str:
    """Thai letters in a path or query become %-escapes; everything else is kept."""
    parts = urllib.parse.urlsplit(url.strip())
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=~-._"),
                                    urllib.parse.quote(parts.query, safe="=&%+,/:;@!$'()*~-._?"), ""))


def trusted(host: str, suffixes) -> bool:
    host = (host or "").lower().split(":")[0]
    return any(host == s or host.endswith("." + s) for s in suffixes)


class Refused(Exception):
    pass


class Guard(urllib.request.HTTPRedirectHandler):
    """A redirect may only lead to a trusted host."""

    def __init__(self, suffixes, extra_host: str = "") -> None:
        self._suffixes, self._extra = suffixes, extra_host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = urllib.parse.urlsplit(newurl).hostname or ""
        if not (trusted(host, self._suffixes) or host == self._extra):
            raise Refused(f"redirect to {host}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, suffixes=TRUSTED, delay: float = DELAY, proxies: dict | None = None, approved_host: str = "") -> dict:
    """One document: {'status', 'data', 'final', 'type', 'reason'}. Never raises for a web problem."""
    handlers = [Guard(suffixes, approved_host)] + ([urllib.request.ProxyHandler(proxies)] if proxies is not None else [])
    opener = urllib.request.build_opener(*handlers)
    opener.addheaders = [("User-Agent", AGENT)]
    parts = urllib.parse.urlsplit(url)
    try:
        robots = urllib.robotparser.RobotFileParser()
        with opener.open(f"{parts.scheme}://{parts.netloc}/robots.txt", timeout=10) as response:
            robots.parse(response.read().decode("utf-8", "replace").splitlines())
        if not robots.can_fetch(AGENT, url):
            return {"status": "ROBOTS", "data": None, "final": url, "type": "", "reason": ""}
    except Exception:  # no robots.txt, or not reachable: the real request will say
        pass
    for attempt in range(TRIES):
        try:
            with opener.open(url, timeout=TIMEOUT) as response:
                size = int(response.headers.get("Content-Length") or 0)
                if size > MAX_BYTES:
                    return {"status": "TOO_LARGE", "data": None, "final": response.geturl(), "type": "", "reason": f"{size} bytes"}
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    return {"status": "TOO_LARGE", "data": None, "final": response.geturl(), "type": "", "reason": ">15 MB"}
                return {"status": "OK", "data": data, "final": response.geturl(),
                        "type": response.headers.get("Content-Type", ""), "reason": ""}
        except urllib.error.HTTPError as error:
            if error.code in RETRY_CODES and attempt + 1 < TRIES:
                time.sleep(delay)
                continue
            status = "BLOCKED" if error.code in BLOCK_CODES else "NOT_FOUND" if error.code in (404, 410) else "HTTP_ERROR"
            return {"status": status, "data": None, "final": url, "type": "", "reason": f"HTTP {error.code}"}
        except Refused as error:
            return {"status": "REFUSED_HOST", "data": None, "final": url, "type": "", "reason": str(error)}
        except urllib.error.URLError as error:
            if isinstance(error.reason, Refused):
                return {"status": "REFUSED_HOST", "data": None, "final": url, "type": "", "reason": str(error.reason)}
            if attempt + 1 < TRIES:
                time.sleep(delay)
                continue
            return {"status": "UNREACHABLE", "data": None, "final": url, "type": "", "reason": str(error.reason)[:80]}
        except (TimeoutError, OSError) as error:
            if attempt + 1 < TRIES:
                time.sleep(delay)
                continue
            return {"status": "UNREACHABLE", "data": None, "final": url, "type": "", "reason": type(error).__name__}
    return {"status": "UNREACHABLE", "data": None, "final": url, "type": "", "reason": ""}


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "svg", "aside"}

    def __init__(self) -> None:
        super().__init__()
        self.out, self.skip, self.main = [], 0, []
        self._in_main = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag in ("main", "article"):
            self._in_main += 1
        if tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4"):
            self._add("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in ("main", "article") and self._in_main:
            self._in_main -= 1
        if tag in ("p", "div", "li", "tr"):
            self._add("\n")

    def handle_data(self, data):
        if not self.skip:
            self._add(re.sub(r"\s+", " ", data))  # as a browser reads it: only a block tag starts a new line

    def _add(self, piece: str) -> None:
        self.out.append(piece)
        if self._in_main:
            self.main.append(piece)


def html_text(data: bytes, content_type: str = "") -> str:
    """The readable text of a web page: its main/article part if it has one, else everything but menus."""
    page = decode(data, content_type)
    parser = _Text()
    parser.feed(page)
    text = html.unescape("".join(parser.main if len("".join(parser.main).strip()) > 200 else parser.out))
    lines = [_SPACE.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def pdf_text(path: Path) -> str | None:
    """Text of a PDF through the separate PDF environment (isolated), or None when it is not set up."""
    python = next((p for p in (ROOT / ".venv-pdf" / "Scripts" / "python.exe", ROOT / ".venv-pdf" / "bin" / "python") if p.is_file()), None)
    if python is None:
        return None
    target = path.with_suffix(".txt")
    try:
        done = subprocess.run([str(python), "-I", str(ROOT / "scripts" / "pdf_to_text.py"), str(path), str(target)],
                              capture_output=True, timeout=300)
    except subprocess.TimeoutExpired:
        return None
    return target.read_text(encoding="utf-8") if done.returncode == 0 and target.is_file() else None


def kind_of(data: bytes, content_type: str) -> str:
    if data[:5] == b"%PDF-":
        return "pdf"
    head = data[:2048].lower()
    if b"<html" in head or b"<!doctype html" in head or "html" in content_type.lower():
        return "html"
    if data.count(b"\x00") == 0 and "text" in content_type.lower():
        return "text"
    return "other"


def examine(row: dict, data: bytes, content_type: str, out: Path) -> dict:
    """Save one document, make its text, and say how sound it is. Returns manifest fields."""
    kind = kind_of(data, content_type)
    expected = row.get("kind", "")
    if kind == "other" or (expected == "pdf" and kind != "pdf"):
        return {"status": "BAD_TYPE", "file": "", "type": kind, "note": f"คาดว่าเป็น {expected or 'เอกสาร'} แต่ได้ {kind}", "sha": hashlib.sha256(data).hexdigest()}
    ext = {"pdf": ".pdf", "html": ".html", "text": ".txt"}[kind]
    name = f"{row['id']}{ext}"
    target = out / name
    target.write_bytes(data)
    text = pdf_text(target) if kind == "pdf" else html_text(data, content_type) if kind == "html" else data.decode("utf-8", "replace")
    result = {"status": "OK", "file": name, "type": kind, "note": "", "sha": hashlib.sha256(data).hexdigest()}
    if text is None:
        return result | {"status": "NO_TEXT", "note": "ไม่มี .venv-pdf จึงยังไม่ได้แปลงข้อความ"}
    if kind != "text":
        (out / f"{row['id']}.txt").write_text(text, encoding="utf-8", newline="\n")
    problems = rules.problems(row.get("title") or row["id"], text)
    thai = sum("฀" <= c <= "๿" for c in text)
    if not problems and (thai < THAI_MIN or thai < THAI_SHARE * len(text)):
        problems.append("แทบไม่มีข้อความภาษาไทย (อาจเป็นภาพสแกน หน้าที่โหลดด้วย JavaScript หรือหน้ารวมลิงก์) ให้เปิดดูเอง")
    split_am = text.count("\u0e4d\u0e32") + text.count("\u0e4d ")
    if split_am >= SPLIT_AM:
        problems.append(f"สระอำแยกชิ้น {split_am} แห่ง (เช่น บําเหนจ็) เป็นอาการคัดลอกจาก PDF ผิด อักษรอื่นอาจเพี้ยนด้วย ต้องเทียบกับต้นฉบับ")
    note = f"ข้อความ {len(text):,} ตัวอักษร (ภาษาไทย {thai:,})"
    if problems:
        return result | {"status": "TEXT_PROBLEM", "note": note + " · " + "; ".join(problems)}
    return result | {"note": note}


def choose(rows: list[dict], only: str) -> tuple[list[dict], list[str]]:
    """The rows named by --only (commas or spaces between ids; none named = all), and the ids that are not in the register."""
    wanted = [w for w in re.split(r"[,\s]+", only) if w]
    known = {r["id"] for r in rows}
    return [r for r in rows if not wanted or r["id"] in wanted], [w for w in wanted if w not in known]


def read_sources(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return [r for r in csv.DictReader(handle) if r.get("id")]


def new_folder(base: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder, n = base / stamp, 1
    while folder.exists():
        n += 1
        folder = base / f"{stamp}-{n}"
    folder.mkdir(parents=True)
    return folder


def line(row: dict, host: str, result: dict, final: str = "", stamp: str = "") -> dict:
    return {"id": row["id"], "ชื่อไฟล์": result.get("file", ""), "ชื่อตามทะเบียน": row.get("title", ""), "หน่วยงาน (โฮสต์)": host,
            "ชนิดแหล่ง": row.get("source_kind", ""), "URL": row.get("url", ""), "URL ปลายทาง": final,
            "วันที่เก็บ": stamp or datetime.now().strftime("%Y-%m-%d"), "sha256": result.get("sha", ""), "ขนาด (ไบต์)": result.get("size", ""),
            "ชนิดไฟล์": result.get("type", ""), "สถานะ": result["status"], "ข้อสังเกต": result.get("note", "") or row.get("note", ""),
            "FAQ ที่รอ": row.get("faq", "")}


def write_report(out: Path, rows: list[dict], title: str) -> None:
    with open(out / "manifest.csv", "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, MANIFEST)
        writer.writeheader()
        writer.writerows(rows)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["สถานะ"]] = counts.get(r["สถานะ"], 0) + 1
    lines = [f"# {title}", "", f"เก็บเมื่อ {datetime.now():%Y-%m-%d %H:%M} · {len(rows)} รายการ", "",
             "| สถานะ | จำนวน |", "|---|---|", *[f"| {LABELS.get(k, k)} | {n} |" for k, n in counts.items()], "",
             "## ทีละรายการ", "", "| id | สถานะ | ขนาด | ข้อสังเกต |", "|---|---|---|---|"]
    lines += [f"| {r['id']} | {LABELS.get(r['สถานะ'], r['สถานะ'])} | {r['ขนาด (ไบต์)']} | {r['ข้อสังเกต']} |" for r in rows]
    manual = [r for r in rows if r["สถานะ"] in ("BLOCKED", "HTTP_ERROR", "UNREACHABLE", "ROBOTS", "BAD_TYPE")]
    if manual:
        lines += ["", "## ต้องเปิดด้วยเบราว์เซอร์แล้วบันทึกเอง", "",
                  "บันทึกไฟล์เป็นชื่อ `<id>.pdf` หรือ `<id>.html` ไว้ในโฟลเดอร์เดียว แล้วรัน `collect_documents.py ingest <โฟลเดอร์>`", ""]
        lines += [f"- `{r['id']}` {r['ชื่อตามทะเบียน']}: {r['URL']}" for r in manual]
    lines += ["", "ไฟล์เหล่านี้ยังไม่ใช่ตัวบทที่ยืนยันแล้ว เจ้าหน้าที่ต้องตรวจว่าเป็นฉบับที่ใช้บังคับก่อนเพิ่มเข้าระบบที่หน้า \"เอกสาร\""]
    (out / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def decode(data: bytes, content_type: str = "") -> str:
    charset = re.search(r"charset=([\w-]+)", content_type, re.I) or re.search(rb"charset=[\"']?([\w-]+)", data[:3000], re.I)
    name = (charset.group(1).decode() if isinstance(charset.group(1), bytes) else charset.group(1)) if charset else "utf-8"
    try:
        return data.decode(name)
    except (LookupError, UnicodeDecodeError):
        return data.decode("cp874", "replace")


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a" and dict(attrs).get("href"):
            self._href, self._text = dict(attrs)["href"], []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.found.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def hub_links(page: str, base: str) -> list[dict]:
    """The document links of a page (PDF, Word, Excel), each once, with the text that names it."""
    parser = _Links()
    parser.feed(page)
    seen, found = set(), []
    for href, text in parser.found:
        if href.startswith(("javascript:", "#", "mailto:")):
            continue
        url = urllib.parse.urljoin(base, html.unescape(href))
        kind = re.search(r"\.(pdf|docx?|xlsx?|pptx?|zip)(\?|$)", url, re.I)
        if not kind or url in seen:
            continue
        seen.add(url)
        found.append({"text": text, "url": url, "type": kind.group(1).lower()})
    return found


def collect_hub(row: dict, host: str, out: Path, suffixes, delay: float, proxies, approved: str) -> list[dict]:
    got = fetch(clean_url(row["url"]), suffixes, delay, proxies, approved_host=approved)
    if got["status"] != "OK":
        return [line(row, host, {"status": got["status"], "note": got["reason"]}, got["final"])]
    links = hub_links(decode(got["data"], got["type"]), got["final"])
    pattern = re.compile(row["follow"]) if row.get("follow") else None
    wanted = [link for link in links if link["type"] == "pdf" and pattern and pattern.search(link["text"])]
    limit = int(row.get("max") or HUB_MAX)
    with open(out / f"{row['id']}-links.csv", "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ข้อความของลิงก์", "URL", "ชนิด", "ตรงเงื่อนไข", "โหลด"])
        taken = {link["url"] for link in wanted[:limit]}
        writer.writerows([[l["text"], l["url"], l["type"], "ใช่" if l in wanted else "", "ใช่" if l["url"] in taken else ""] for l in links])
    note = f"พบลิงก์เอกสาร {len(links)} ลิงก์ (PDF {sum(l['type'] == 'pdf' for l in links)}) ตรงเงื่อนไข {len(wanted)} โหลด {min(len(wanted), limit)}; รายการเต็มใน {row['id']}-links.csv"
    done = [line(row, host, {"status": "OK" if links else "EMPTY", "note": note, "file": f"{row['id']}-links.csv", "type": "hub"}, got["final"])]
    for number, link in enumerate(wanted[:limit], 1):
        sub = {"id": f"{row['id']}-{number:02d}", "title": link["text"][:rules.MAX_TITLE], "url": link["url"], "kind": "pdf", "faq": row.get("faq", ""),
               "source_kind": "linked", "allow": "yes", "note": f"ลิงก์จากหน้า {row['id']}"}
        link_host = urllib.parse.urlsplit(link["url"]).hostname or ""
        if not trusted(link_host, suffixes):
            done.append(line(sub, link_host, {"status": "REFUSED_HOST", "note": f"{link_host} ไม่อยู่ในรายการเว็บที่ไว้ใจ"}))
            continue
        time.sleep(delay)
        item = fetch(clean_url(link["url"]), suffixes, delay, proxies)
        if item["status"] != "OK":
            done.append(line(sub, link_host, {"status": item["status"], "note": item["reason"]}, item["final"]))
            continue
        done.append(line(sub, link_host, examine(sub, item["data"], item["type"], out) | {"size": len(item["data"])}, item["final"]))
    return done


def _plain(fragment: str) -> str:
    parser = _Text()
    parser.feed(fragment)
    text = html.unescape("".join(parser.out)).replace("\u00a0", " ")
    return "\n".join(l for l in (_SPACE.sub(" ", x).strip() for x in text.splitlines()) if l)


def faq_ids(page: str) -> list[tuple[str, str]]:
    """(type, id) of each question on a list page, in order."""
    return list(dict.fromkeys(re.findall(r"popupAjaxDialog\('(\w+)','(\d+)'\)", page)))


def jsonp(text: str) -> dict:
    found = re.search(r"\w+\(\s*(\{.*\})\s*\)\s*;?\s*$", text, re.S)
    return json.loads(found.group(1)) if found else {}


def with_query(url: str, **changes) -> str:
    parts = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    query.update({k: str(v) for k, v in changes.items()})
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), ""))


def collect_faq(row: dict, host: str, out: Path, suffixes, delay: float, proxies, approved: str) -> list[dict]:
    """Every question of a FAQ list page and its answer, read through the site's own detail service."""
    base = clean_url(row["url"])
    parts = urllib.parse.urlsplit(base)
    ids: list[tuple[str, str]] = []
    pages, number = 1, 1
    while number <= min(pages, FAQ_PAGES_MAX):
        if number > 1:
            time.sleep(delay)
        got = fetch(with_query(base, page=number, perpage=FAQ_PER_PAGE), suffixes, delay, proxies, approved_host=approved)
        if got["status"] != "OK":
            if not ids:
                return [line(row, host, {"status": got["status"], "note": got["reason"]}, got["final"])]
            break
        page = decode(got["data"], got["type"])
        pages = max([pages, *(int(n) for n in re.findall(r"changePage\((\d+)\)", page))])
        ids += [i for i in faq_ids(page) if i not in ids]
        number += 1
    if not ids:
        return [line(row, host, {"status": "EMPTY", "note": "ไม่พบรายการคำถามในหน้านี้ (โครงหน้าอาจเปลี่ยน)"}, base)]
    limit = int(row.get("max") or 1000)
    records, failed = [], 0
    for kind, item in ids[:limit]:
        time.sleep(delay)
        url = f"{parts.scheme}://{parts.netloc}{DETAIL}?" + urllib.parse.urlencode({"t": 1, "news_id": item, "asset_type": kind, "callback": "cgdCallback"})
        detail = fetch(url, suffixes, delay, proxies, approved_host=approved)
        try:
            result = jsonp(decode(detail["data"] or b"", detail["type"])).get("result") if detail["status"] == "OK" else None
        except ValueError:
            result = None
        if not result:
            failed += 1
            continue
        records.append({"ลำดับ": len(records) + 1, "รหัสในเว็บ": item, "คำถาม": _plain(result.get("Headline", "")),
                        "คำตอบ": _plain(result.get("detail", "")), "วันที่ประกาศ": result.get("postDate", ""),
                        "ผู้เข้าชม": result.get("pageView", ""), "ไฟล์แนบ": json.dumps(result.get("attach") or [], ensure_ascii=False),
                        "ลิงก์รายละเอียด": url, "ลิงก์รายการ": base, "วันที่เก็บ": datetime.now().strftime("%Y-%m-%d")})
    name = row["id"]
    if records:
        with open(out / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, list(records[0]))
            writer.writeheader()
            writer.writerows(records)
        (out / f"{name}.txt").write_text("\n\n".join(
            f"คำถาม: {r['คำถาม']}\nคำตอบ: {r['คำตอบ']}\n(ที่มา {r['ลิงก์รายการ']} รหัส {r['รหัสในเว็บ']} ประกาศ {r['วันที่ประกาศ']})" for r in records) + "\n",
            encoding="utf-8", newline="\n")
    empty = sum(1 for r in records if not r["คำตอบ"])
    note = f"{len(records)} คำถาม จาก {len(ids)} รายการ ({pages} หน้า)" + (f"; อ่านรายละเอียดไม่ได้ {failed}" if failed else "") + (f"; ไม่มีคำตอบ {empty}" if empty else "")
    status = "OK" if records and not failed else "TEXT_PROBLEM" if records else "UNREACHABLE"
    return [line(row, host, {"status": status, "note": note, "file": f"{name}.csv" if records else "", "type": "faq",
                             "size": sum(len(r["คำตอบ"]) for r in records)}, base)]


def collect(rows: list[dict], out: Path, suffixes=TRUSTED, delay: float = DELAY, proxies: dict | None = None) -> list[dict]:
    done = []
    for number, row in enumerate(rows):
        url, host = clean_url(row["url"]), urllib.parse.urlsplit(row["url"]).hostname or ""
        approved = row.get("allow", "yes").strip().lower()
        if approved == "no":
            result = {"status": "NOT_ALLOWED", "note": row.get("note", "")}
            done.append(line(row, host, result))
            continue
        if not trusted(host, suffixes) and approved != "approved":
            done.append(line(row, host, {"status": "REFUSED_HOST", "note": f"{host} ไม่อยู่ในรายการเว็บที่ไว้ใจ (ถ้าตรวจแล้ว ให้ตั้ง allow=approved)"}))
            continue
        if number:
            time.sleep(delay)
        if row.get("kind") in ("hub", "faq"):
            handler = collect_hub if row["kind"] == "hub" else collect_faq
            done += handler(row, host, out, suffixes, delay, proxies, host if approved == "approved" else "")
            continue
        got = fetch(url, suffixes, delay, proxies, approved_host=host if approved == "approved" else "")
        if got["status"] != "OK":
            done.append(line(row, host, {"status": got["status"], "note": got["reason"]}, got["final"]))
            continue
        result = examine(row, got["data"], got["type"], out) | {"size": len(got["data"])}
        done.append(line(row, host, result, got["final"]))
    return done


def ingest(folder: Path, sources: list[dict], out: Path) -> list[dict]:
    """Files a person saved from a browser: the same checks, written into a new folder."""
    known = {r["id"]: r for r in sources}
    done = []
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".pdf", ".html", ".htm", ".txt")]
    made = {p.stem for p in files if p.suffix.lower() != ".txt"}  # a .txt beside a PDF/page of the same name was made from it
    for path in sorted(p for p in files if not (p.suffix.lower() == ".txt" and p.stem in made)):
        row = known.get(path.stem, {"id": path.stem, "title": path.stem, "url": "", "kind": path.suffix.lstrip(".").lower().replace("htm", "html")})
        data = path.read_bytes()
        said = {".html": "text/html", ".htm": "text/html", ".txt": "text/plain"}.get(path.suffix.lower(), "")  # a saved file has no header
        result = examine(row, data, said, out) | {"size": len(data)}
        done.append(line(row, urllib.parse.urlsplit(row.get("url", "")).hostname or "", result, stamp=datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")))
    return done


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("fetch", "ingest"))
    parser.add_argument("folder", nargs="?")
    parser.add_argument("--sources", type=Path, default=SOURCES)
    parser.add_argument("--only", default="")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--trusted", default=",".join(TRUSTED))
    args = parser.parse_args(argv)
    rows = read_sources(args.sources)
    out = new_folder(args.out)
    if args.command == "fetch":
        rows, missing = choose(rows, args.only)
        if missing:
            print("ไม่พบ id ในทะเบียน: " + ", ".join(missing) + " (ใส่ --only ในเครื่องหมายคำพูด เช่น --only \"08,faq-pension\")")
        done = collect(rows, out, tuple(s.strip() for s in args.trusted.split(",") if s.strip()))
        title = "เก็บเอกสารจากเว็บทางการ"
    else:
        if not args.folder or not Path(args.folder).is_dir():
            print("ระบุโฟลเดอร์ที่เก็บไฟล์ที่บันทึกด้วยมือ")
            return 2
        done = ingest(Path(args.folder), rows, out)
        title = "ตรวจไฟล์ที่บันทึกด้วยมือ"
    write_report(out, done, title)
    print(f"{title}: {len(done)} รายการ ที่ {out}")
    for r in done:
        print(f"  {r['id']:8} {LABELS.get(r['สถานะ'], r['สถานะ'])}  {r['ข้อสังเกต'][:70]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
