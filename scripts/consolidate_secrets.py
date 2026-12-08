"""Move secrets from loose note files into .env. Prints variable names only, never values.

Existing .env values are kept. The note files are not deleted: do that yourself after checking.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.settings import load_settings  # noqa: E402

KEY_NOTES, LINE_NOTES = "ai key.txt", "line-bot-info.txt"


def from_notes(root: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    if (root / KEY_NOTES).is_file():
        found["OPENROUTER_API_KEY"] = (root / KEY_NOTES).read_text(encoding="utf-8-sig").strip()
    if (root / LINE_NOTES).is_file():
        text = (root / LINE_NOTES).read_text(encoding="utf-8-sig")
        secrets = set(re.findall(r"(?i)channel secret\s*[:=]?\s*([0-9a-f]{32})\b", text))
        if len(secrets) > 1:
            raise SystemExit(f"{LINE_NOTES} has two different channel secrets; keep one")
        token = re.search(r"(?i)channel access token[^\n]*\n?\s*([A-Za-z0-9+/=]{100,})", text)
        channel = re.search(r"(?i)channel id\s*[:=]?\s*(\d+)", text)
        users = dict.fromkeys(re.findall(r"\bU[0-9a-f]{32}\b", text))
        found |= {"LINE_CHANNEL_ID": channel[1] if channel else "",
                  "LINE_CHANNEL_SECRET": next(iter(secrets), ""),
                  "LINE_CHANNEL_ACCESS_TOKEN": token[1] if token else "",
                  "LINE_TESTER_IDS": ",".join(users)}
    return {name: value for name, value in found.items() if value}


def consolidate(root: Path) -> list[str]:
    """Write missing values into .env, filling empty placeholders. Returns the names added."""
    env_file = root / ".env"
    source = env_file if env_file.is_file() else root / ".env.example"
    lines = source.read_text(encoding="utf-8-sig").splitlines() if source.is_file() else []
    present = load_settings(root, {})
    added = {k: v for k, v in from_notes(root).items() if k not in present}
    pending = dict(added)
    for index, line in enumerate(lines):
        name = line.partition("=")[0].strip()
        if name in pending:
            lines[index] = f"{name}={pending.pop(name)}"
    lines += [f"{name}={value}" for name, value in pending.items()]
    if added or not env_file.is_file():
        temporary = env_file.with_name(".env.tmp")  # ignored by the .env.* rule
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        temporary.replace(env_file)
    return sorted(added)


def main() -> int:
    added = consolidate(ROOT)
    print("added to .env:", ", ".join(added) or "nothing")
    print("configured:", ", ".join(sorted(load_settings(ROOT, {}))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
