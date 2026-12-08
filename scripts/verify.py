"""Run every automated check with one command. --log FILE also records evidence."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = [
    ["scripts/check_secrets.py"],
    ["scripts/check_imports.py"],
    ["scripts/validate_ssot.py", "--check"],  # do not rewrite what pytest compares
    ["scripts/kanban.py", "check"],
    ["-m", "pytest", "-q", "-p", "no:cacheprovider"],
]


def run(args: list[str]) -> tuple[int, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    return done.returncode, (done.stdout + done.stderr).strip()


def fingerprints() -> list[str]:
    files = [p for d in ("src", "scripts", "tests", "ssot") for p in (ROOT / d).rglob("*")
             if p.is_file() and "__pycache__" not in p.parts]
    return [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}"
            for p in sorted(files)]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()

    dirty = " (with uncommitted changes)" if run(["git", "status", "--porcelain"])[1] else ""
    lines = [f"time: {dt.datetime.now().astimezone().isoformat(timespec='seconds')}",
             f"commit: {run(['git', 'rev-parse', 'HEAD'])[1]}{dirty}",
             f"platform: {platform.system()} {platform.machine()}, Python {platform.python_version()}"]
    failed = 0
    for check in CHECKS:
        code, output = run([sys.executable, *check])
        failed += code != 0
        lines += [f"--- python {' '.join(check)}", output, f"exit={code}"]
    lines.append("RESULT: " + ("FAIL" if failed else "OK"))
    print("\n".join(lines))
    if args.log:
        args.log.parent.mkdir(parents=True, exist_ok=True)
        args.log.write_text("\n".join([*lines, "--- sha256", *fingerprints()]) + "\n",
                            encoding="utf-8", newline="\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
