"""The contact page: shows only what the file says, and the bot sends its address when asked."""

import json
import threading
import urllib.request
from pathlib import Path

from p6ri.composition import build_gateway
from p6ri.infrastructure.webhook_server import create_server
from p6ri.presentation import contact_page

ROOT = Path(__file__).resolve().parents[1]


def test_numbers_can_be_tapped_and_missing_details_say_so():
    page = contact_page.render({"units": [{"name": "หน่วยก", "phone": "0 2270 6400, 0 2127 7000"}, {"name": "หน่วยข"}]})
    assert 'href="tel:022706400"' in page and 'href="tel:021277000"' in page
    assert contact_page.WAITING in page.split("หน่วยข")[1]


def test_what_the_file_says_is_never_run_as_html():
    page = contact_page.render({"units": [{"name": "<script>x</script>", "website": "javascript:alert(1)"}]})
    assert "<script>" not in page and 'href="javascript' not in page


def test_the_file_in_the_project_makes_a_page_and_a_broken_one_does_not(tmp_path):
    assert contact_page.load(ROOT / "config" / "contact.json")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert contact_page.load(tmp_path / "bad.json") is None
    assert json.loads((ROOT / "config" / "contact.json").read_text(encoding="utf-8"))["units"]


def test_the_server_serves_it_and_nothing_else():
    server = create_server(lambda *a: (200, []), lambda item: None, port=0,
                           pages={"/contact": lambda: contact_page.render({"title": "ติดต่อ"}).encode()})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    root = f"http://127.0.0.1:{server.server_port}"
    try:
        with opener.open(root + "/contact", timeout=5) as reply:
            assert reply.status == 200 and "ติดต่อ" in reply.read().decode()
        try:
            opener.open(root + "/config/contact.json", timeout=5)
            raise AssertionError("served a file")
        except urllib.error.HTTPError as error:
            assert error.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_asking_to_contact_the_staff_is_a_handoff():
    gateway = build_gateway()
    for text in ("ติดต่อเจ้าหน้าที่", "ขอติดต่อเจ้าหน้าที่"):
        assert gateway.chat("u", text)["code"] == "handoff"
