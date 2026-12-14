"""Sending the library (FAQs, documents, audio) from the PC to the server without touching its history.

Everything here is made up: a small library, a pretend server folder, pretend keys.
"""

import hashlib
import json
import sqlite3
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

import library_apply as applying
import pack_library as packing
from p6ri.adapters.knowledge_db import SCHEMA_REVISION, KnowledgeBase
from p6ri.domain.faq import SearchEntry
from p6ri.infrastructure.migrate import upgrade

SECRET = "-".join(("PRETEND", "KEY", "0123456789", "NOT", "REAL"))  # made up; must never be in a pack
HISTORY = b"pretend chat history of the server " * 40
LIVE = "LIVE (ไม่มีคนฟัง)"  # how the bot marks audio it made while answering
DB = "data/knowledge/knowledge.db"


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def add_audio(root: Path, key: str, content: bytes, approved_by: str) -> None:
    (root / "data" / "audio").mkdir(parents=True, exist_ok=True)
    (root / "data" / "audio" / f"{key}.m4a").write_bytes(content)
    connection = sqlite3.connect(root / DB)
    connection.execute("INSERT INTO audio_assets(key,text,voice,file,duration_ms,sha256,created,approved_by,"
                       "approved_at) VALUES(?,?,?,?,?,?,?,?,?)",
                       (key, f"ข้อความ {key}", "v", f"{key}.m4a", 1000, hashlib.sha256(content).hexdigest(),
                        "2026-12-01", approved_by, "2026-12-01"))
    connection.commit()
    connection.close()


def library(root: Path, questions: int) -> KnowledgeBase:
    (root / "data" / "knowledge").mkdir(parents=True)
    upgrade(root / DB)
    base = KnowledgeBase(root / DB)
    for number in range(questions):
        base.register(SearchEntry(f"Q{number}", f"คำถามสมมติ {number}", ("อีกแบบ",)), "หมวด", 1)
    return base


@pytest.fixture
def pc(tmp_path):
    """The PC: a library of three questions, one document text, one audio file; and things that must stay home."""
    root = tmp_path / "pc"
    base = library(root, 3)
    documents = root / "data" / "documents"
    documents.mkdir(parents=True)
    (documents / "doc-a.txt").write_text("ข้อความเอกสารสมมติ", encoding="utf-8")
    (documents / "stray.txt").write_text("not registered", encoding="utf-8")
    (documents / "doc-a.pdf").write_bytes(b"%PDF pretend")
    base.add_document("doc-a", "เอกสารสมมติ", "ab" * 32, "data/documents/doc-a.txt")
    base.add_document("doc-b", "เอกสารสแกน", "cd" * 32, "data/documents/doc-a.pdf")
    add_audio(root, "aaaa", b"pc audio", "ผู้ฟัง")
    (root / "data" / "audio" / "orphan.m4a").write_bytes(b"no row")
    (root / ".env").write_text(f"LINE_CHANNEL_SECRET={SECRET}\n", encoding="utf-8")
    (root / "data" / "state").mkdir()
    (root / "data" / "state" / "p6ri.db").write_bytes(b"stale history " + SECRET.encode())
    return root


@pytest.fixture
def server(tmp_path):
    """The server: its own code, an older library of one question, and the live history."""
    root = tmp_path / "server"
    library(root, 1)
    code = root / "src" / "p6ri" / "adapters"
    code.mkdir(parents=True)
    (code / "knowledge_db.py").write_text(f'SCHEMA_REVISION = "{SCHEMA_REVISION}"\n', encoding="utf-8")
    (root / "data" / "state").mkdir()
    (root / "data" / "state" / "p6ri.db").write_bytes(HISTORY)
    (root / ".env").write_text("LINE_CHANNEL_SECRET=server-pretend\n", encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def said(lines: list[str]) -> str:
    return "\n".join(lines)


def repack(source: Path, target: Path, add: dict[str, bytes] | None = None, change: dict | None = None) -> Path:
    """The same pack with members added or changed, as someone tampering with it would make."""
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            new.writestr(name, (change or {}).get(name, old.read(name)))
        for name, data in (add or {}).items():
            new.writestr(name, data)
    return target


# ----- the pack -----

def test_the_pack_holds_only_the_library_and_no_secret(pc):
    made, manifest = packing.pack(pc, commit="abc1234")
    assert made == pc / "data" / "deploy" / "p6ri-library.zip"
    with zipfile.ZipFile(made) as pack:
        names = sorted(pack.namelist())
        everything = b"".join(pack.read(name) for name in names)
        inside = json.loads(pack.read("manifest.json"))
    assert names == ["__main__.py", "data/audio/aaaa.m4a", "data/documents/doc-a.txt", DB, "manifest.json"]
    assert SECRET.encode() not in everything
    assert inside == manifest
    assert manifest["schema_revision"] == SCHEMA_REVISION and manifest["source_commit"] == "abc1234"
    assert manifest["counts"]["faq_items"] == 3 and manifest["counts"]["stages"] == {"question": 3}
    assert datetime.fromisoformat(manifest["made_at"]).tzinfo is not None
    assert set(manifest["files"]) == {"data/audio/aaaa.m4a", "data/documents/doc-a.txt", DB}
    applying.check_names(names)  # what the server will accept


def test_the_pack_does_not_change_the_pc(pc):
    before = snapshot(pc)
    made, _ = packing.pack(pc, commit="abc1234")
    made.unlink()
    assert snapshot(pc) == before


# ----- applying on the server -----

def test_apply_backs_up_replaces_and_reports_and_leaves_the_history_alone(pc, server):
    made, _ = packing.pack(pc, commit="abc1234")
    old_library, env = sha(server / DB), sha(server / ".env")
    lines: list[str] = []
    backup = applying.apply(made, server, out=lines.append,
                            now=lambda: datetime(2026, 12, 14, 9, 30, tzinfo=timezone.utc))
    assert backup == server / "data" / "knowledge" / "backups" / "library-20261214T093000Z"
    assert sha(backup / "knowledge.db") == old_library
    assert applying.counts(server / DB)["faq_items"] == 3
    assert KnowledgeBase(server / DB).counts()["faq_items"] == 3  # the server's code opens it
    assert (server / "data" / "state" / "p6ri.db").read_bytes() == HISTORY and sha(server / ".env") == env
    assert (server / "data" / "documents" / "doc-a.txt").read_text(encoding="utf-8") == "ข้อความเอกสารสมมติ"
    assert (server / "data" / "audio" / "aaaa.m4a").read_bytes() == b"pc audio"
    assert not list((server / "data" / "knowledge").glob("*.incoming"))
    text = said(lines)
    assert "คำถามทั้งหมด" in text and "1 -> 3" in text and "abc1234" in text and "Reload" in text and "rollback" in text


def test_the_library_is_replaced_whole_and_audio_the_server_made_is_not_carried_over(pc, server):
    """The Owner's choice (2026-12-14): a plain replacement. The bot makes such a clip again when asked."""
    add_audio(server, "bbbb", b"made on the server", LIVE)
    made, _ = packing.pack(pc, commit="abc1234")
    lines: list[str] = []
    applying.apply(made, server, out=lines.append)
    connection = sqlite3.connect(server / DB)
    rows = dict(connection.execute("SELECT key, approved_by FROM audio_assets"))
    connection.close()
    assert rows == {"aaaa": "ผู้ฟัง"} and any("แทนที่ทั้งหมด" in line for line in lines)
    assert (server / "data" / "audio" / "bbbb.m4a").read_bytes() == b"made on the server"  # files are never deleted


def test_a_library_for_other_code_is_refused_and_nothing_changes(pc, server):
    made, _ = packing.pack(pc, commit="abc1234")
    (server / "src" / "p6ri" / "adapters" / "knowledge_db.py").write_text('SCHEMA_REVISION = "0006"\n', encoding="utf-8")
    before = snapshot(server)
    with pytest.raises(applying.Refused) as refusal:
        applying.apply(made, server, out=lambda line: None)
    assert "0006" in str(refusal.value) and SCHEMA_REVISION in str(refusal.value) and "ไม่ตรง" in str(refusal.value)
    assert snapshot(server) == before


@pytest.mark.parametrize("name", [
    "../evil.txt", "data/documents/../../.env", "/home/user/x.txt", ".env", "data/state/p6ri.db",
    "data\\state\\p6ri.db", "src/p6ri/composition.py", "data/documents/deeper/x.txt", "data/audio/x.py",
    "data/knowledge/other.db", "data/documents/.hidden.txt", "C:/x.txt"])
def test_a_pack_with_anything_outside_the_library_is_refused_and_nothing_changes(pc, server, tmp_path, name):
    made, _ = packing.pack(pc, commit="abc1234")
    bad = repack(made, tmp_path / "bad.zip", add={name: b"x"})
    before = snapshot(server)
    with pytest.raises(applying.Refused) as refusal:
        applying.apply(bad, server, out=lambda line: None)
    assert "นอกคลังความรู้" in str(refusal.value)
    assert snapshot(server) == before
    assert not (tmp_path / "evil.txt").exists()


def test_a_pack_whose_content_does_not_match_its_manifest_is_refused(pc, server, tmp_path):
    made, _ = packing.pack(pc, commit="abc1234")
    bad = repack(made, tmp_path / "bad.zip", change={"data/documents/doc-a.txt": b"changed on the way"})
    before = snapshot(server)
    with pytest.raises(applying.Refused):
        applying.apply(bad, server, out=lambda line: None)
    assert snapshot(server) == before


def test_a_folder_that_is_not_the_server_is_refused(pc, tmp_path):
    made, _ = packing.pack(pc, commit="abc1234")
    (tmp_path / "empty").mkdir()
    with pytest.raises(applying.Refused):
        applying.apply(made, tmp_path / "empty", out=lambda line: None)
    assert not list((tmp_path / "empty").iterdir())


# ----- going back -----

def test_rollback_restores_the_previous_library_byte_for_byte(pc, server):
    add_audio(server, "aaaa", b"the server's own take", LIVE)  # the same clip, made separately on each side
    old_library = (server / DB).read_bytes()
    made, _ = packing.pack(pc, commit="abc1234")
    applying.apply(made, server, out=lambda line: None)
    new_library = (server / DB).read_bytes()
    assert new_library != old_library and (server / "data" / "audio" / "aaaa.m4a").read_bytes() == b"pc audio"
    lines: list[str] = []
    backup = applying.rollback(server, out=lines.append)
    assert (server / DB).read_bytes() == old_library
    assert (server / "data" / "audio" / "aaaa.m4a").read_bytes() == b"the server's own take"
    assert (backup / "replaced.db").read_bytes() == new_library  # what was taken out is kept too
    assert (server / "data" / "state" / "p6ri.db").read_bytes() == HISTORY
    assert "3 -> 1" in said(lines) and "Reload" in said(lines)
    with pytest.raises(applying.Refused):  # nothing further back
        applying.rollback(server, out=lambda line: None)


def test_rollback_without_a_backup_is_refused(server):
    before = snapshot(server)
    with pytest.raises(applying.Refused):
        applying.rollback(server, out=lambda line: None)
    assert snapshot(server) == before


def test_only_the_last_backups_are_kept(pc, server):
    made, _ = packing.pack(pc, commit="abc1234")
    for minute in range(applying.BACKUPS_KEPT + 2):
        applying.apply(made, server, out=lambda line: None,
                       now=lambda: datetime(2026, 12, 14, 9, minute, tzinfo=timezone.utc))
    kept = sorted(p.name for p in (server / "data" / "knowledge" / "backups").iterdir())
    assert len(kept) == applying.BACKUPS_KEPT and kept[-1] == f"library-20261214T09{applying.BACKUPS_KEPT + 1:02d}00Z"


# ----- the way the Owner runs it: the zip itself is the program -----

def run(made: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-X", "utf8", "-I", str(made), *arguments],
                          capture_output=True, text=True, encoding="utf-8")


def test_the_zip_runs_on_the_server_with_nothing_but_python(pc, server):
    made, _ = packing.pack(pc, commit="abc1234")
    old_library = sha(server / DB)
    looked = run(made, "check", str(server))
    assert looked.returncode == 0 and "ยังไม่ได้เปลี่ยนอะไร" in looked.stdout and sha(server / DB) == old_library
    applied = run(made, "apply", str(server))
    assert applied.returncode == 0 and "สำเร็จ" in applied.stdout and "1 -> 3" in applied.stdout
    assert applying.counts(server / DB)["faq_items"] == 3
    back = run(made, "rollback", str(server))
    assert back.returncode == 0 and sha(server / DB) == old_library
    assert (server / "data" / "state" / "p6ri.db").read_bytes() == HISTORY


def test_a_refusal_is_said_in_thai_and_fails_the_command(pc, server):
    made, _ = packing.pack(pc, commit="abc1234")
    (server / "src" / "p6ri" / "adapters" / "knowledge_db.py").write_text('SCHEMA_REVISION = "0006"\n', encoding="utf-8")
    refused = run(made, "apply", str(server))
    assert refused.returncode == 1 and "ปฏิเสธ" in refused.stdout and "Traceback" not in refused.stderr
    assert run(made, "nonsense").returncode == 2


def test_the_program_in_the_zip_is_the_reviewed_script(pc):
    made, _ = packing.pack(pc, commit="abc1234")
    with zipfile.ZipFile(made) as pack:
        assert pack.read("__main__.py") == Path(applying.__file__).read_bytes()
    assert "p6ri." not in Path(applying.__file__).read_text(encoding="utf-8").replace("p6ri.db", "")  # stands alone
