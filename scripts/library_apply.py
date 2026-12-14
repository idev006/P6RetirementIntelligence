"""Put a library pack (made by pack_library.py) in place on the server. Travels inside the pack as __main__.py.

On the server, in the Bash console (ROOT is the bot's folder, e.g. ~/p6ri):

  python3 ~/p6ri-library.zip check ROOT      look only: is the pack acceptable, what would change
  python3 ~/p6ri-library.zip apply ROOT      back up the library, then replace it
  python3 ~/p6ri-library.zip rollback ROOT   put the library of before the last apply back

Only the library is touched: data/knowledge/knowledge.db, data/documents/*.txt, data/audio/*.m4a.
The history (data/state/), .env and the code are never opened for writing. Python's standard library
only, and nothing of the bot is imported, so it runs whatever code the server has.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

DATABASE = "data/knowledge/knowledge.db"
MANIFEST = "manifest.json"
PROGRAM = "__main__.py"
SIMPLE = r"[A-Za-z0-9][A-Za-z0-9._-]*"
ALLOWED = re.compile(rf"data/documents/{SIMPLE}\.txt|data/audio/{SIMPLE}\.m4a")
CODE = "src/p6ri/adapters/knowledge_db.py"  # where the server's code says which schema it needs
REVISION = re.compile(r"^SCHEMA_REVISION\s*=\s*[\"'](\w+)[\"']", re.MULTILINE)
UNHEARD = "LIVE (ไม่มีคนฟัง)"  # audio the bot made while answering (adapters/audio_catalog.py)
BACKUPS_KEPT = 5
AUDIO_COLUMNS = "key,text,voice,file,duration_ms,sha256,created,approved_by,approved_at"
TOTALS = (("faq_items", "คำถามทั้งหมด"), ("faq_versions", "คำตอบทุกฉบับ"), ("phrasings", "วิธีถามแบบอื่น"),
          ("documents", "เอกสาร"), ("audio_assets", "ไฟล์เสียง"), ("releases", "รอบเผยแพร่"))


class Refused(Exception):
    """Nothing was changed; the message says why, in Thai."""


def check_names(names: list[str]) -> None:
    """A pack may hold the program, the manifest, the library database, document texts and audio. Nothing else."""
    outside = [n for n in names if n not in (PROGRAM, MANIFEST, DATABASE) and not ALLOWED.fullmatch(n)]
    if outside:
        raise Refused("ไฟล์ zip มีสิ่งที่อยู่นอกคลังความรู้: " + ", ".join(repr(n) for n in outside[:5]))
    if len(set(names)) != len(names):
        raise Refused("ไฟล์ zip มีชื่อไฟล์ซ้ำกัน")
    for needed in (MANIFEST, DATABASE):
        if needed not in names:
            raise Refused(f"ไฟล์ zip ไม่ใช่ชุดคลังความรู้ (ไม่มี {needed})")


def counts(path: Path) -> dict:
    """What a person can read back: the schema revision, totals, and how many FAQs are at each stage."""
    connection = sqlite3.connect(f"{Path(path).as_uri()}?mode=ro", uri=True)
    try:
        def one(sql: str):
            try:
                row = connection.execute(sql).fetchone()
                return row[0] if row else None
            except sqlite3.OperationalError:
                return None
        found = {"revision": one("SELECT version_num FROM alembic_version")}
        for table, _ in TOTALS:
            found[table] = one(f"SELECT COUNT(*) FROM {table}")
        found["released"] = one("SELECT COUNT(*) FROM release_items WHERE release_id=(SELECT MAX(id) FROM releases)")
        try:
            found["stages"] = dict(connection.execute("SELECT stage, COUNT(*) FROM faq_status GROUP BY stage ORDER BY stage"))
        except sqlite3.OperationalError:
            found["stages"] = {}
        return found
    finally:
        connection.close()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stamp(now) -> str:
    return (now() if now else datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")


def _expected_revision(root: Path) -> str:
    code = root / CODE
    found = REVISION.search(code.read_text(encoding="utf-8-sig")) if code.is_file() else None
    if not found or not (root / DATABASE).is_file():
        raise Refused(f"{root} ไม่ใช่โฟลเดอร์ของบอท (ต้องมี {CODE} และ {DATABASE})")
    return found[1]


def _read_pack(pack_file: Path) -> tuple[dict, dict[str, bytes]]:
    """The manifest and every library file of an acceptable pack; refuses before anything is written."""
    try:
        with zipfile.ZipFile(pack_file) as pack:
            check_names(pack.namelist())
            manifest = json.loads(pack.read(MANIFEST).decode("utf-8"))
            files = {name: pack.read(name) for name in pack.namelist() if name not in (PROGRAM, MANIFEST)}
    except (zipfile.BadZipFile, OSError, ValueError) as error:
        raise Refused(f"อ่านไฟล์ zip ไม่ได้: {error}") from None
    listed = manifest.get("files", {}) if isinstance(manifest, dict) else {}
    wrong = sorted(n for n in {*files, *listed} if n not in files or listed.get(n, {}).get("sha256") != _sha(files[n]))
    if wrong:
        raise Refused("เนื้อหาใน zip ไม่ตรงกับรายการที่บันทึกไว้ตอนแพ็ก (ไฟล์อาจเสียระหว่างอัปโหลด): " + ", ".join(wrong[:5]))
    return manifest, files


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def _examine(incoming: Path, expected: str) -> None:
    """The database of the pack must be whole and of the schema the server's code needs."""
    try:
        connection = sqlite3.connect(incoming)
        try:
            row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
            sound = connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        finally:
            connection.close()
    except sqlite3.DatabaseError as error:
        raise Refused(f"ฐานความรู้ใน zip เปิดไม่ได้: {error}") from None
    revision = row[0] if row else None
    if revision != expected:
        raise Refused(f"รุ่นโครงสร้างฐานความรู้ไม่ตรงกัน: ใน zip เป็น {revision} แต่โค้ดบนเซิร์ฟเวอร์ต้องการ {expected} "
                      "ให้อัปเดตโค้ดบนเซิร์ฟเวอร์ (หรือแพ็กจากเครื่องที่โค้ดรุ่นเดียวกัน) ก่อน แล้วค่อยลองใหม่")
    if not sound:
        raise Refused("ฐานความรู้ใน zip เสียหาย (quick_check ไม่ผ่าน)")


def _swap(live: Path, incoming: Path, keep: Path, prepare=None) -> None:
    """Copy the live file to `keep` byte for byte, then put `incoming` in its place in one step.

    A write lock is held meanwhile, so the copy is not taken in the middle of the bot's own write.
    """
    if live.with_name(live.name + "-wal").exists():
        raise Refused("ฐานความรู้บนเซิร์ฟเวอร์อยู่ในโหมด WAL ซึ่งคัดลอกทั้งไฟล์ไม่ได้อย่างปลอดภัย: ยังไม่ได้เปลี่ยนอะไร")
    lock = sqlite3.connect(live, timeout=30, isolation_level=None)
    try:
        try:
            lock.execute("BEGIN IMMEDIATE")  # also settles a write that was cut short
        except sqlite3.OperationalError as error:
            raise Refused(f"ฐานความรู้กำลังถูกใช้งานอยู่ ลองใหม่อีกครั้ง ({error})") from None
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(live, keep)
        if _sha(keep.read_bytes()) != _sha(live.read_bytes()):
            shutil.rmtree(keep.parent) if keep.name == "knowledge.db" else keep.unlink()
            raise Refused("สำรองฐานความรู้ไม่สำเร็จ (สำเนาไม่ตรงกับต้นฉบับ): ยังไม่ได้เปลี่ยนอะไร")
        if prepare:
            prepare()
        if os.name == "nt":  # Windows cannot replace a file that is open
            lock.close()
        os.replace(incoming, live)
    finally:
        lock.close()


def _carry_audio(incoming: Path, live: Path) -> int:
    """Keep the record of audio the server made while answering, so those files stay playable."""
    connection = sqlite3.connect(incoming)
    try:
        connection.execute("ATTACH DATABASE ? AS old", (str(live),))
        carried = connection.execute(
            f"INSERT INTO audio_assets({AUDIO_COLUMNS}) SELECT {AUDIO_COLUMNS} FROM old.audio_assets o "
            "WHERE o.approved_by=? AND o.key NOT IN (SELECT key FROM audio_assets) "
            "AND o.file NOT IN (SELECT file FROM audio_assets)", (UNHEARD,)).rowcount
        connection.commit()
        connection.execute("DETACH DATABASE old")
        return carried
    finally:
        connection.close()


def _report(out, before: dict, after: dict) -> None:
    out(f"  รุ่นโครงสร้าง: {before['revision']} -> {after['revision']}")
    for key, label in TOTALS:
        out(f"  {label}: {before[key]} -> {after[key]}")
    out(f"  เผยแพร่อยู่: {before['released']} -> {after['released']}")
    for stage in sorted({*before["stages"], *after["stages"]}):
        out(f"  ขั้น {stage}: {before['stages'].get(stage, 0)} -> {after['stages'].get(stage, 0)}")


def _folders(root: Path) -> list[Path]:
    return sorted(p for p in (root / DATABASE).parent.joinpath("backups").glob("library-*") if (p / "knowledge.db").is_file())


def check(pack_file: Path, root: Path, out=print) -> dict:
    """Everything apply would refuse is refused here too; nothing on the server changes."""
    root, live = Path(root), Path(root) / DATABASE
    expected = _expected_revision(root)
    manifest, files = _read_pack(Path(pack_file))
    incoming = live.with_name(live.name + ".incoming")
    try:
        _write(incoming, files[DATABASE])
        _examine(incoming, expected)
        before, after = counts(live), counts(incoming)
    finally:
        incoming.unlink(missing_ok=True)
    out(f"ชุดคลังความรู้: แพ็กเมื่อ {manifest.get('made_at')} จากโค้ด {manifest.get('source_commit')}")
    out("ตอนนี้ -> ถ้านำไปใช้")
    _report(out, before, after)
    out("ตรวจผ่าน ยังไม่ได้เปลี่ยนอะไร")
    return manifest


def apply(pack_file: Path, root: Path, out=print, now=None) -> Path:
    """Back the library up, replace it with the pack's, say what changed. Returns the backup folder."""
    root, live = Path(root), Path(root) / DATABASE
    expected = _expected_revision(root)
    manifest, files = _read_pack(Path(pack_file))
    incoming = live.with_name(live.name + ".incoming")
    folder = live.parent / "backups" / f"library-{_stamp(now)}"
    if folder.exists():
        raise Refused(f"มีชุดสำรอง {folder.name} อยู่แล้ว รอสักครู่แล้วลองใหม่")
    carried: list[int] = []
    try:
        _write(incoming, files[DATABASE])
        _examine(incoming, expected)
        before = counts(live)
        _swap(live, incoming, folder / "knowledge.db", lambda: carried.append(_carry_audio(incoming, live)))
    finally:
        incoming.unlink(missing_ok=True)
    overwritten = []
    for name, data in sorted(files.items()):  # documents and audio: added, never deleted
        target = root / name
        if name == DATABASE or (target.is_file() and target.read_bytes() == data):
            continue
        if target.is_file():  # kept for rollback
            _write(folder / "files" / name, target.read_bytes())
            overwritten.append(name)
        _write(target.with_name(target.name + ".incoming"), data)
        os.replace(target.with_name(target.name + ".incoming"), target)
    after = counts(live)
    (folder / "applied.json").write_text(json.dumps(
        {"manifest": {k: v for k, v in manifest.items() if k != "files"}, "overwritten": overwritten,
         "before": before, "after": after}, ensure_ascii=False, indent=1), encoding="utf-8")
    for old in _folders(root)[:-BACKUPS_KEPT]:
        shutil.rmtree(old)
    out(f"สำเร็จ: ใช้คลังความรู้ที่แพ็กเมื่อ {manifest.get('made_at')} จากโค้ด {manifest.get('source_commit')}")
    out("ก่อน -> หลัง")
    _report(out, before, after)
    out(f"  เสียงที่บอทสร้างเองบนเซิร์ฟเวอร์ เก็บไว้ต่อ: {carried[0]} ไฟล์")
    out(f"สำรองของเดิมไว้ที่ {folder.relative_to(root).as_posix()}")
    out("ประวัติแชต (data/state/) และ .env ไม่ถูกแตะ")
    out("ขั้นต่อไป: กด Reload ที่หน้า Web แล้วทดลองถามบอทหนึ่งคำถาม")
    out("ถ้าต้องการย้อนกลับ: สั่งคำสั่งเดิมโดยเปลี่ยน apply เป็น rollback แล้วกด Reload")
    return folder


def rollback(root: Path, out=print) -> Path:
    """Put back, byte for byte, the library that the last apply replaced. Returns the backup folder used."""
    root, live = Path(root), Path(root) / DATABASE
    _expected_revision(root)  # is this the bot's folder
    usable = [p for p in _folders(root) if not (p / "restored.json").exists()]
    if not usable:
        raise Refused("ไม่มีชุดสำรองให้ย้อนกลับ: ยังไม่ได้เปลี่ยนอะไร")
    folder = usable[-1]
    before, expected = counts(live), _expected_revision(root)
    if counts(folder / "knowledge.db")["revision"] != expected:
        raise Refused(f"ชุดสำรอง {folder.name} เป็นโครงสร้างคนละรุ่นกับโค้ดบนเซิร์ฟเวอร์ตอนนี้ ({expected}): ยังไม่ได้เปลี่ยนอะไร")
    incoming = live.with_name(live.name + ".incoming")
    try:
        shutil.copyfile(folder / "knowledge.db", incoming)
        _swap(live, incoming, folder / "replaced.db")
    finally:
        incoming.unlink(missing_ok=True)
    kept = folder / "files"
    for saved in sorted(p for p in kept.rglob("*") if p.is_file()) if kept.is_dir() else []:
        target = root / saved.relative_to(kept)
        _write(target.with_name(target.name + ".incoming"), saved.read_bytes())
        os.replace(target.with_name(target.name + ".incoming"), target)
    (folder / "restored.json").write_text(json.dumps({"at": _stamp(None)}), encoding="utf-8")
    out(f"ย้อนกลับสำเร็จ: ใช้คลังความรู้ของก่อนหน้า ({folder.name})")
    out("ก่อน -> หลัง")
    _report(out, before, counts(live))
    out("ประวัติแชต (data/state/) และ .env ไม่ถูกแตะ")
    out("ขั้นต่อไป: กด Reload ที่หน้า Web")
    return folder


def main(arguments: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    pack_file = Path(sys.argv[0])
    if not zipfile.is_zipfile(pack_file):  # run as a plain script: the pack is named first
        pack_file, arguments = (Path(arguments[1]), [arguments[0], *arguments[2:]]) if len(arguments) > 1 else (None, [])
    if len(arguments) != 2 or arguments[0] not in ("check", "apply", "rollback"):
        print(__doc__)
        return 2
    root = Path(arguments[1]).expanduser().resolve()
    try:
        if arguments[0] == "rollback":
            rollback(root)
        else:
            (check if arguments[0] == "check" else apply)(pack_file, root)
    except Refused as refusal:
        print(f"ปฏิเสธ: {refusal}")
        return 1
    except (OSError, sqlite3.Error) as error:  # e.g. the disk is full half way
        print(f"ผิดพลาดกลางคัน: {error}")
        print("ถ้ามีข้อความว่าสำรองแล้วหรือไม่แน่ใจ ให้สั่ง rollback เพื่อกลับไปใช้คลังเดิม แล้วแจ้งทีมพัฒนา")
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
