"""The same core on another computer, with the standard library only.

  portability_smoke.py export FILE     answer synthetic questions, change settings, export them
  portability_smoke.py import FILE     import them on this host and answer the same questions

Prints one JSON line: what two hosts must agree on. All content is synthetic.
"""

from __future__ import annotations

import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.dont_write_bytecode = True

from p6ri.composition import build_gateway  # noqa: E402
from p6ri.domain.theme import SYSTEM_ADMIN  # noqa: E402

QUESTIONS = ("จองห้องประชุมยังไง", "สวัสดี", "เรื่องที่ไม่มีในระบบเลย")
CHANGES = {"retrieval.min_score": "0.35", "context.retention_days": "7"}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 2 or argv[0] not in ("export", "import"):
        print(__doc__)
        return 2
    gateway = build_gateway()
    run = lambda name, payload: gateway.execute(name, payload, SYSTEM_ADMIN)
    if argv[0] == "export":
        run("config.set", CHANGES)
        Path(argv[1]).write_text(run("config.export", {})["text"], encoding="utf-8")
    else:
        result = run("config.import", {"json": Path(argv[1]).read_text(encoding="utf-8")})
        if result["kind"] == "error":
            print(result["text"], file=sys.stderr)
            return 1
    settings = json.loads(run("config.export", {})["text"])["values"]
    replies = [(r["kind"], r["code"], r["text"]) for r in
               (gateway.chat(f"smoke-{n}", q) for n, q in enumerate(QUESTIONS))]
    digest = lambda value: hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    print(json.dumps({"system": platform.system(), "python": platform.python_version(),
                      "settings": digest(settings), "replies": digest(replies),
                      "kinds": [r[0] for r in replies]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
