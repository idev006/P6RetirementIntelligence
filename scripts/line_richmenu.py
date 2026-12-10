"""The menu at the bottom of the LINE chat. Installing or removing it changes the LINE channel for everyone.

  line_richmenu.py status                 which menus the channel has (made through the API)
  line_richmenu.py install [--dry-run]    create it from config/menu.json, send the picture, show it to everyone;
                                          earlier menus of the same name made by this script are then deleted
  line_richmenu.py remove                 delete the menus this script made

The picture is cut into equal squares, one per entry of "buttons" (rows of labels). Tapping a square sends
its label as a message, which the bot answers.
"""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.line_api import LineClient, load_line_config  # noqa: E402

NAME = "p6ri-main"
WIDTH, HEIGHT = 2500, 1686  # the large menu size LINE accepts


def definition(config: dict) -> dict:
    rows = config["buttons"]
    areas = []
    for r, row in enumerate(rows):
        top, bottom = HEIGHT * r // len(rows), HEIGHT * (r + 1) // len(rows)
        for c, say in enumerate(row):
            left, right = WIDTH * c // len(row), WIDTH * (c + 1) // len(row)
            areas.append({"bounds": {"x": left, "y": top, "width": right - left, "height": bottom - top},
                          "action": {"type": "message", "label": say[:20], "text": say}})
    return {"size": {"width": WIDTH, "height": HEIGHT}, "selected": True, "name": NAME,
            "chatBarText": config.get("bar_text", "เมนู"), "areas": areas}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] not in (["status"], ["install"], ["remove"]):
        print(__doc__)
        return 2
    config = json.loads((ROOT / "config" / "menu.json").read_text(encoding="utf-8"))
    menu, image = definition(config), (ROOT / config["image"]).read_bytes()
    if "--dry-run" in argv:
        print(json.dumps(menu, ensure_ascii=False, indent=1))
        print(f"image {len(image)} bytes")
        return 0
    client = LineClient(load_line_config(ROOT).access_token)
    try:
        ours = [m["richMenuId"] for m in client.rich_menus() if m.get("name") == NAME]
        if argv[0] == "install":
            made = client.create_rich_menu(menu)
            client.upload_rich_menu_image(made, image)
            client.show_rich_menu_to_everyone(made)
            print("installed", made)
        if argv[0] in ("install", "remove"):
            for old in ours:
                client.delete_rich_menu(old)
                print("deleted", old)
        print("menus now:", [(m.get("name"), m["richMenuId"]) for m in client.rich_menus()])
    except urllib.error.HTTPError as error:
        print("LINE API error:", error.code, error.read().decode("utf-8", "replace")[:300])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
