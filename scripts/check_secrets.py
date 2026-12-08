"""Block obvious secrets and Thai citizen ID numbers before they reach a public repository.

Pattern based: a clean result does not prove that no secret or personal data exists.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "OpenRouter key": re.compile(r"sk-or-v1-[0-9a-f]{32,}"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\b(?:ghp_|github_pat_)[A-Za-z0-9_]{30,}"),
    "assigned secret": re.compile(
        r"(?i)(?:secret|token|password|api_key)\w*[\"']?\s*[=:]\s*[\"'][A-Za-z0-9+/=_-]{24,}[\"']"),
}
CITIZEN_ID = re.compile(r"(?<![\w-])\d[- ]?\d{4}[- ]?\d{5}[- ]?\d{2}[- ]?\d(?![\w-])")


def is_citizen_id(candidate: str) -> bool:
    digits = [int(c) for c in candidate if c.isdigit()]
    total = sum(d * weight for d, weight in zip(digits[:12], range(13, 1, -1)))
    return len(digits) == 13 and (11 - total % 11) % 10 == digits[12]


def findings(text: str) -> list[tuple[int, str]]:
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        out += [(number, name) for name, pattern in PATTERNS.items() if pattern.search(line)]
        if any(is_citizen_id(m) for m in CITIZEN_ID.findall(line)):
            out.append((number, "Thai citizen ID"))
    return out


def candidate_files(root: Path = ROOT) -> list[Path]:
    """Tracked files plus untracked files that are not ignored."""
    done = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                          cwd=root, capture_output=True, check=True)
    return [root / name for name in done.stdout.decode("utf-8").split("\0") if name]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    found = []
    for path in candidate_files():
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            # Report location and type only, never the matched value.
            found += [f"{path.relative_to(ROOT).as_posix()}:{n}: {kind}"
                      for n, kind in findings(text)]
    print("\n".join(found) if found else "OK: no secret patterns found")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
