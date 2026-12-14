"""Pack the library only (FAQs, documents, audio) into data/deploy/p6ri-library.zip, for the server.

  pack_library.py

In the zip: data/knowledge/knowledge.db (copied with SQLite's backup, so the staff screen may stay open),
the document texts and the audio files that database names, a manifest, and the program that puts it in
place on the server (scripts/library_apply.py, as __main__.py). Never .env, never data/state, never keys:
the server's chat history is not in it and is not touched by it. See docs/runbooks/PYTHONANYWHERE.md.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import library_apply  # noqa: E402
from p6ri.adapters.knowledge_db import SCHEMA_REVISION  # noqa: E402

OUTPUT = Path("data") / "deploy" / "p6ri-library.zip"


def source_commit(root: Path) -> str:
    """The commit of the code that made the pack, marked when files differ from it."""
    def git(*arguments: str) -> str:
        return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=True).stdout.strip()
    try:
        return git("rev-parse", "--short", "HEAD") + ("+changes" if git("status", "--porcelain", "--untracked-files=no") else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def named_files(copy: Path, root: Path) -> tuple[list[str], list[str]]:
    """(files to send, names left out) among the document texts and audio the database refers to."""
    connection = sqlite3.connect(copy)
    try:
        names = [row[0].replace("\\", "/") for row in connection.execute("SELECT object_key FROM document_versions")]
        names += [f"data/audio/{row[0]}" for row in connection.execute("SELECT file FROM audio_assets")]
    finally:
        connection.close()
    wanted = sorted({n for n in names if n.endswith((".txt", ".m4a"))})  # scans (PDF) stay on the PC
    send = [n for n in wanted if library_apply.ALLOWED.fullmatch(n) and (root / n).is_file()]
    return send, [n for n in wanted if n not in send]


def pack(root: Path, commit: str | None = None) -> tuple[Path, dict]:
    """Returns the zip and its manifest."""
    root = Path(root)
    target = root / OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "knowledge.db"
        source, made = sqlite3.connect(root / library_apply.DATABASE), sqlite3.connect(copy)
        try:
            source.backup(made)
        finally:
            source.close()
            made.close()
        counts = library_apply.counts(copy)
        if counts["revision"] != SCHEMA_REVISION:
            raise RuntimeError(f"knowledge database is at revision {counts['revision']}, this code needs "
                               f"{SCHEMA_REVISION}: run scripts/knowledge.py upgrade")
        send, left_out = named_files(copy, root)
        content = {library_apply.DATABASE: copy.read_bytes(), **{name: (root / name).read_bytes() for name in send}}
    manifest = {
        "format": 1,
        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_commit": source_commit(root) if commit is None else commit,
        "schema_revision": counts["revision"],
        "counts": counts,
        "left_out": left_out,
        "files": {name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
                  for name, data in sorted(content.items())},
    }
    program = Path(library_apply.__file__).read_bytes()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr(library_apply.PROGRAM, program)
        out.writestr(library_apply.MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
        for name, data in sorted(content.items()):
            out.writestr(name, data)
    with zipfile.ZipFile(target) as out:  # the server would refuse anything else; better to learn it here
        library_apply.check_names(out.namelist())
    return target, manifest


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 1:
        raise SystemExit(__doc__)
    made, about = pack(ROOT)
    totals = about["counts"]
    print(made, f"{made.stat().st_size / 1e6:.1f} MB")
    print(f"โค้ด {about['source_commit']}  โครงสร้าง {about['schema_revision']}  แพ็กเมื่อ {about['made_at']}")
    print(f"คำถาม {totals['faq_items']}  คำตอบทุกฉบับ {totals['faq_versions']}  เอกสาร {totals['documents']}  "
          f"ไฟล์เสียง {totals['audio_assets']}  ไฟล์ใน zip {len(about['files'])}")
    print("ขั้น:", "  ".join(f"{stage} {count}" for stage, count in totals["stages"].items()))
    if about["left_out"]:
        print("ไม่ได้ใส่ (ไม่พบไฟล์ หรือชื่อไฟล์ไม่อยู่ในรูปแบบที่อนุญาต):", ", ".join(about["left_out"]))
    print("ไม่มีกุญแจ ไม่มีประวัติแชต: อัปโหลดไฟล์นี้ในหน้า Files แล้วทำตาม docs/runbooks/PYTHONANYWHERE.md")
