"""Pack what a web host needs into data/deploy/p6ri.zip.

  pack_server.py https://NAME.pythonanywhere.com

The zip holds the keys and the chat history: upload it only to a host the Owner approved, then delete it.
Databases are copied with SQLite's backup, so the bot may keep running. Nothing secret is printed.

For a FIRST installation only. The zip carries this computer's data/state/p6ri.db: unpacking data/ over a
server that is already live wipes its chat history. To send FAQs, documents and audio to a live server use
pack_library.py, which packs the library alone.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.settings import load_settings  # noqa: E402

OUTPUT = Path("data") / "deploy" / "p6ri.zip"
FOLDERS = ("src", "config", "ssot", "web/dist-calc", "data/audio")
FILES = ("data/calc/trial_code.txt", "data/voice/google_usage.json")
DATABASES = ("data/knowledge/knowledge.db", "data/state/p6ri.db")
# Only what the bot reads; anything else in .env stays here.
KEYS = ("LINE_CHANNEL_ID", "LINE_CHANNEL_SECRET", "LINE_CHANNEL_ACCESS_TOKEN", "LINE_TESTER_IDS",
        "LINE_PSEUDONYM_KEY", "OPENROUTER_API_KEY", "GOOGLE_TTS_API_KEY")


def pack(root: Path, address: str, environ=None) -> tuple[Path, list[str]]:
    """Returns the zip and the names of the settings put in it."""
    if not address.startswith("https://"):
        raise ValueError("the public address must be HTTPS")
    settings = load_settings(root) if environ is None else load_settings(root, environ)
    chosen = {name: settings[name] for name in KEYS if settings.get(name)}
    chosen["P6RI_PUBLIC_URL"] = address.rstrip("/")
    target = root / OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for name in FOLDERS:
            for path in sorted((root / name).rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    out.write(path, path.relative_to(root).as_posix())
        for name in FILES:
            if (root / name).is_file():
                out.write(root / name, name)
        for name in DATABASES:
            copy = Path(folder) / Path(name).name
            source, made = sqlite3.connect(root / name), sqlite3.connect(copy)
            try:
                source.backup(made)
            finally:
                source.close()
                made.close()
            out.write(copy, name)
        out.writestr(".env", "".join(f"{name}={value}\n" for name, value in chosen.items()))
    return target, sorted(chosen)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    made, names = pack(ROOT, sys.argv[1])
    print(made, f"{made.stat().st_size / 1e6:.1f} MB")
    print("settings:", ", ".join(names))
    print("WARNING: first installation only. On a live server unpacking data/ wipes its chat history; "
          "to update the library use scripts/pack_library.py")
