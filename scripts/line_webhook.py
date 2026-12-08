"""Show, set or test the bot's webhook endpoint. Setting it changes the LINE channel.

  line_webhook.py status
  line_webhook.py set https://example.trycloudflare.com
"""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.line_api import LineClient, load_line_config  # noqa: E402
from p6ri.infrastructure.webhook_server import PATH  # noqa: E402


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    client = LineClient(load_line_config(ROOT).access_token)
    try:
        if argv[:1] == ["set"]:
            url = argv[1].rstrip("/")
            if not url.startswith("https://"):
                raise SystemExit("the webhook must be HTTPS")
            client.set_webhook(url + PATH)
            print("test:", json.dumps(client.test_webhook(), ensure_ascii=False))
        print("status:", json.dumps(client.webhook_endpoint(), ensure_ascii=False))
    except urllib.error.HTTPError as error:
        print("LINE API error:", error.code, error.read().decode("utf-8", "replace")[:300])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
