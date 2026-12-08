"""Download the public documents listed in docs/project/documents.json into data/documents.

data/ is ignored by Git. Only government (.go.th) and public organisation (.or.th) hosts
are accepted, and only files that start like a PDF are kept.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "project" / "documents.json"
TARGET = ROOT / "data" / "documents"
ALLOWED_SUFFIXES = (".go.th", ".or.th")
MAX_BYTES = 80 * 1024 * 1024


def allowed(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").endswith(ALLOWED_SUFFIXES)


def download(url: str) -> tuple[bytes, str]:
    if not allowed(url):
        raise ValueError("host not allowed")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (document-fetcher)"})
    with urllib.request.urlopen(request, timeout=120) as response:
        final = response.geturl()
        if not allowed(final):
            raise ValueError("redirected to a host that is not allowed")
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("file too large")
    if not data.startswith(b"%PDF-"):
        raise ValueError("not a PDF")
    return data, final


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    TARGET.mkdir(parents=True, exist_ok=True)
    index_path = TARGET / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    failed = 0
    for item in json.loads(MANIFEST.read_text(encoding="utf-8")):
        path = TARGET / f"{item['id']}.pdf"
        if path.exists():
            print(f"KEEP  {item['id']}")  # never overwrite an existing file
            continue
        try:
            data, final = download(item["url"])
        except Exception as exc:  # report and continue with the other documents
            failed += 1
            print(f"FAIL  {item['id']}: {type(exc).__name__}: {exc}")
            continue
        path.write_bytes(data)
        index[item["id"]] = {
            "title": item["title"], "url": item["url"], "final_url": final,
            "retrieved": dt.date.today().isoformat(), "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        print(f"OK    {item['id']}: {len(data) / 1024:.0f} KB")
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
