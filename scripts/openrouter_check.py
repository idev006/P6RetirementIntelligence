"""Check the OpenRouter key and list candidate models. Costs nothing and never prints the key."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.openrouter import API, load_api_key  # noqa: E402

VENDORS = ("openai/", "google/", "anthropic/", "qwen/", "mistralai/", "deepseek/")


def get(path: str, key: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    request = urllib.request.Request(f"{API}{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    info = get("/key", load_api_key(ROOT))["data"]
    # "label" can contain part of the key, so only these fields are shown.
    print({k: info.get(k) for k in ("limit", "limit_remaining", "usage", "is_free_tier")})

    rows = []
    for model in get("/models")["data"]:
        price = model.get("pricing", {})
        into, out = float(price.get("prompt", -1)), float(price.get("completion", -1))
        if (model["id"].startswith(VENDORS) and into > 0 and ":" not in model["id"]
                and "structured_outputs" in model.get("supported_parameters", [])
                and into <= 0.5e-6):
            rows.append((model.get("created", 0), model["id"], into * 1e6, out * 1e6))
    for _, name, into, out in sorted(rows, reverse=True)[:12]:
        print(f"{name:45} in ${into:.3f}/M  out ${out:.3f}/M")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
