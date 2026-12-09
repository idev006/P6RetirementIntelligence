"""The document collector: what it fetches, what it refuses, and what it says about each file. A local server stands in
for the web; nothing here reaches the Internet."""

import csv
import hashlib
import json
from urllib.parse import parse_qs, urlsplit
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import collect_documents as cd
import pytest

THAI = ("มาตรา ๕ ผู้ใดรับราชการมาแล้วไม่น้อยกว่า ๒๕ ปีบริบูรณ์ และออกจากราชการ ให้มีสิทธิได้รับบำนาญปกติ "
        "ทั้งนี้เป็นข้อความสมมติสำหรับทดสอบเท่านั้น ไม่ใช่กฎหมายจริง ") * 4
PAGE = f"<html><head><title>x</title></head><body><nav>เมนู หน้าแรก ติดต่อเรา</nav><main><p>{THAI}</p></main><footer>ลิขสิทธิ์</footer></body></html>"
hits: dict[str, int] = {}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body=b"", kind="text/html; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)) if "big" not in self.path else "16000000")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if "big" not in self.path:
            self.wfile.write(body)

    def do_GET(self):
        hits[self.path] = hits.get(self.path, 0) + 1
        path = self.path
        if path == "/robots.txt":
            return self.reply(200, b"User-agent: *\nDisallow: /secret\n", "text/plain")
        parsed = urlsplit(path)
        if parsed.path == "/hub_long.html":
            return self.reply(200, ("<html><body><main><a href='/files/long.pdf'>บำเหน็จบำนาญ " + "ข้อความยาว " * 40 + "</a></main></body></html>").encode())
        if parsed.path == "/empty.html":
            return self.reply(200, PAGE.encode())
        if parsed.path.startswith("/files/"):
            return self.reply(200, b"%PDF-1.4 a file", "application/pdf")
        if parsed.path == "/hub.html":
            port = self.server.server_port
            body = ("<html><body><nav><a href='/menu.html'>เมนู</a></nav><main>"
                    "<a href='/files/a.pdf'>พระราชบัญญัติบำเหน็จบำนาญข้าราชการ</a>"
                    "<a href='/files/a.pdf'>ซ้ำกัน</a>"
                    "<a href='/files/b.pdf'>ระเบียบการงบประมาณ</a>"
                    "<a href='/files/c.pdf'>กฎกระทรวงบำนาญพิเศษ</a>"
                    "<a href='/files/d.xls'>ตารางบำนาญ</a>"
                    "<a href=\"javascript:go('x')\">บำเหน็จ</a>"
                    "<a href='http://other.invalid:1/x.pdf'>บำเหน็จจากเว็บอื่น</a>"
                    "</main></body></html>")
            return self.reply(200, body.encode())
        if parsed.path == "/cs/internet/internet/P_FAQs_test.html":
            number = int(parse_qs(parsed.query).get("page", ["1"])[0])
            rows = {1: [(101, "คำถามหนึ่ง"), (102, "คำถามสอง")], 2: [(103, "คำถามสาม"), (104, "คำถามสี่ที่อ่านไม่ได้")]}.get(number, [])
            cells = "".join(f"<tr><td>{i}</td><td><a href=\"javascript:popupAjaxDialog('News','{i}');\">{q}</a></td><td>10</td></tr>" for i, q in rows)
            nav = "".join(f"<li><a href='javascript:changePage({n})'>{n}</a></li>" for n in (1, 2))
            return self.reply(200, f"<html><body><form><table>{cells}</table><ul class='pagination'>{nav}</ul></form></body></html>".encode())
        if parsed.path == "/cs/internet/internet/services/getNewsDetail.html":
            item = parse_qs(parsed.query)["news_id"][0]
            if item == "104":
                return self.reply(404, b"no")
            payload = {"result": {"id": int(item), "Headline": f"คำถามรหัส {item} ", "pageView": "7", "images": [], "attach": [],
                                  "detail": f"<div><div>ตอบข้อ {item}&nbsp;ตาม<b>หนังสือ</b></div><div>ให้เบิกได้ \r\n\t ต่อไป</div></div>",
                                  "postDate": "2 มิถุนายน 2565"}}
            return self.reply(200, ("\n\n\t \ncgdCallback(" + json.dumps(payload, indent=2) + ")").encode())
        routes = {
            "/ok.html": (200, PAGE.encode()), "/doc.pdf": (200, b"%PDF-1.4 not a real file", "application/pdf"),
            "/blocked": (403, b"no"), "/missing": (404, b"no"), "/down": (503, b"no"), "/login.html": (200, b"<html>login</html>"),
            "/mojibake.html": (200, f"<html><body><main><p>{THAI}{chr(0xf700) * 40}</p></main></body></html>".encode()),
            "/big.pdf": (200, b""), "/secret": (200, PAGE.encode()),
            "/split.html": (200, f"<html><body><main><p>{THAI}ขั้นตอนการนําสิทธิในบําเหนจ็ ตกทอด การนําเงิน และ นํา กับ บําเหน็จ</p></main></body></html>".replace("นำ", "นํา").encode()),
            "/thin.html": (200, ("<html><body><main><p>" + "This page has no Thai text at all, only English words. " * 20 + "</p></main></body></html>").encode()),
            "/links.html": (200, ("<html><body><main><p>ข่าว list of links to open one by one</p></main></body></html>").encode()),
        }
        if path == "/flaky":
            return self.reply(503 if hits[path] == 1 else 200, PAGE.encode() if hits[path] > 1 else b"wait")
        if path == "/redirect":
            return self.reply(302, b"", extra={"Location": f"http://localhost:{self.server.server_port}/ok.html"})
        if path in routes:
            code, body, *kind = routes[path]
            return self.reply(code, body, *(kind or []))
        self.reply(404, b"no")


@pytest.fixture
def web():
    hits.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def row(web, path, **over):
    return {"id": path.strip("/").split(".")[0], "title": "เอกสารสมมติ", "url": web + path, "kind": "html", "faq": "C99-001",
            "source_kind": "original", "allow": "yes", "note": ""} | over


def run(rows, tmp_path):
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    done = cd.collect(rows, out, suffixes=("127.0.0.1",), delay=0, proxies={})
    return {r["id"]: r for r in done}, out


def test_a_good_page_is_saved_with_its_text_hash_and_only_its_main_part(web, tmp_path):
    done, out = run([row(web, "/ok.html")], tmp_path)
    r = done["ok"]
    assert r["สถานะ"] == "OK" and r["ชื่อไฟล์"] == "ok.html" and r["ชนิดไฟล์"] == "html"
    assert r["sha256"] == hashlib.sha256((out / "ok.html").read_bytes()).hexdigest() and r["FAQ ที่รอ"] == "C99-001"
    text = (out / "ok.txt").read_text(encoding="utf-8")
    assert "ผู้ใดรับราชการ" in text and "เมนู" not in text and "ลิขสิทธิ์" not in text


def test_a_refusal_is_reported_and_never_worked_around(web, tmp_path):
    done, _ = run([row(web, "/blocked"), row(web, "/missing"), row(web, "/down")], tmp_path)
    assert done["blocked"]["สถานะ"] == "BLOCKED" and hits["/blocked"] == 1  # asked once, not again
    assert done["missing"]["สถานะ"] == "NOT_FOUND" and hits["/missing"] == 1
    assert done["down"]["สถานะ"] == "HTTP_ERROR" and hits["/down"] == cd.TRIES  # a server error is tried once more, no more


def test_a_server_error_that_passes_on_the_second_try_is_taken(web, tmp_path):
    done, _ = run([row(web, "/flaky")], tmp_path)
    assert done["flaky"]["สถานะ"] == "OK" and hits["/flaky"] == 2


def test_only_trusted_hosts_are_fetched_and_a_redirect_cannot_leave_them(web, tmp_path):
    done, _ = run([row(web, "/redirect")], tmp_path)
    assert done["redirect"]["สถานะ"] == "REFUSED_HOST"
    out = tmp_path / "other"
    out.mkdir()
    untrusted = cd.collect([row(web, "/ok.html")], out, suffixes=("example.go.th",), delay=0, proxies={})[0]
    assert untrusted["สถานะ"] == "REFUSED_HOST" and "/ok.html" not in hits  # not even asked
    approved = cd.collect([row(web, "/ok.html", allow="approved")], out, suffixes=("example.go.th",), delay=0, proxies={})[0]
    assert approved["สถานะ"] == "OK"  # a person's explicit exception
    skipped = cd.collect([row(web, "/ok.html", allow="no")], out, suffixes=("127.0.0.1",), delay=0, proxies={})[0]
    assert skipped["สถานะ"] == "NOT_ALLOWED"


def test_robots_and_size_limits_are_honoured_before_the_body_is_read(web, tmp_path):
    done, _ = run([row(web, "/secret"), row(web, "/big.pdf", kind="pdf")], tmp_path)
    assert done["secret"]["สถานะ"] == "ROBOTS" and "/secret" not in hits
    assert done["big"]["สถานะ"] == "TOO_LARGE"


def test_a_file_that_is_not_what_it_should_be_or_whose_thai_is_damaged_is_flagged(web, tmp_path):
    done, out = run([row(web, "/login.html", kind="pdf"), row(web, "/mojibake.html"), row(web, "/doc.pdf", kind="pdf")], tmp_path)
    assert done["login"]["สถานะ"] == "BAD_TYPE" and not (out / "login.html").exists()  # a login page is not kept as a PDF
    assert done["mojibake"]["สถานะ"] == "TEXT_PROBLEM" and "เสียหาย" in done["mojibake"]["ข้อสังเกต"]
    assert done["doc"]["ชนิดไฟล์"] == "pdf" and done["doc"]["สถานะ"] in ("NO_TEXT", "TEXT_PROBLEM")  # saved, hashed, said honestly
    assert (out / "doc.pdf").read_bytes().startswith(b"%PDF-")


def test_a_page_with_almost_no_thai_is_not_called_readable(web, tmp_path):
    done, out = run([row(web, "/thin.html"), row(web, "/links.html"), row(web, "/ok.html")], tmp_path)
    for name in ("thin", "links"):
        assert done[name]["สถานะ"] == "TEXT_PROBLEM", name
    assert "แทบไม่มีข้อความภาษาไทย" in done["thin"]["ข้อสังเกต"] and done["ok"]["สถานะ"] == "OK"


def test_a_pdf_copied_with_split_vowels_is_flagged_for_comparison_with_the_original(web, tmp_path):
    done, _ = run([row(web, "/split.html")], tmp_path)
    assert done["split"]["สถานะ"] == "TEXT_PROBLEM" and "สระอำแยกชิ้น" in done["split"]["ข้อสังเกต"]


def test_checking_a_folder_a_run_made_counts_each_document_once(web, tmp_path):
    done, out = run([row(web, "/ok.html")], tmp_path)
    again = cd.ingest(out, [row(web, "/ok.html")], cd.new_folder(tmp_path / "again"))
    assert [r["id"] for r in again] == ["ok"] and again[0]["สถานะ"] == "OK"  # ok.txt beside ok.html is not another document


def test_a_hub_page_lists_every_document_link_and_downloads_only_the_chosen_few(web, tmp_path):
    hub = row(web, "/hub.html", kind="hub", follow="บำเหน็จ|บำนาญ", max="2", faq="C03-007")
    done, out = run([hub], tmp_path)
    assert done["hub"]["สถานะ"] == "OK" and "ตรงเงื่อนไข" in done["hub"]["ข้อสังเกต"]
    links = list(csv.DictReader(open(out / "hub-links.csv", encoding="utf-8-sig")))
    assert [l["ชนิด"] for l in links] == ["pdf", "pdf", "pdf", "xls", "pdf"]  # one a.pdf, no javascript link, no menu page
    assert [l["โหลด"] for l in links] == ["ใช่", "", "ใช่", "", ""] and links[1]["ข้อความของลิงก์"] == "ระเบียบการงบประมาณ"
    assert {"hub-01", "hub-02"} <= set(done) and "hub-03" not in set(done)  # the cap of two
    assert (out / "hub-01.pdf").read_bytes().startswith(b"%PDF-") and done["hub-01"]["FAQ ที่รอ"] == "C03-007"
    assert "/files/b.pdf" not in hits and "/files/d.xls" not in hits  # what was not chosen was not fetched


def test_a_hub_without_a_pattern_only_lists_and_a_link_to_another_host_is_not_followed(web, tmp_path):
    done, out = run([row(web, "/hub.html", kind="hub")], tmp_path)
    assert set(done) == {"hub"} and not [h for h in hits if h.startswith("/files/")]
    done, out = run([row(web, "/hub.html", kind="hub", follow="บำเหน็จ|บำนาญ", max="9")], tmp_path)
    refused = [r for r in done.values() if r["สถานะ"] == "REFUSED_HOST"]
    assert len(refused) == 1 and refused[0]["หน่วยงาน (โฮสต์)"] == "other.invalid" and "other.invalid" not in "".join(hits)


def test_a_faq_page_is_read_question_by_question_across_pages(web, tmp_path):
    faq = row(web, "/cs/internet/internet/P_FAQs_test.html?page_locale=th_TH", kind="faq", id="faq-test")
    done, out = run([faq], tmp_path)
    r = done["faq-test"]
    assert r["สถานะ"] == "TEXT_PROBLEM" and "3 คำถาม จาก 4 รายการ (2 หน้า)" in r["ข้อสังเกต"] and "อ่านรายละเอียดไม่ได้ 1" in r["ข้อสังเกต"]
    rows = list(csv.DictReader(open(out / "faq-test.csv", encoding="utf-8-sig")))
    assert [x["รหัสในเว็บ"] for x in rows] == ["101", "102", "103"]
    assert rows[0]["คำถาม"] == "คำถามรหัส 101" and rows[0]["คำตอบ"] == "ตอบข้อ 101 ตามหนังสือ\nให้เบิกได้ ต่อไป"  # markup, entities and spacing gone
    assert rows[0]["วันที่ประกาศ"] == "2 มิถุนายน 2565" and rows[0]["ผู้เข้าชม"] == "7"
    text = (out / "faq-test.txt").read_text(encoding="utf-8")
    assert text.startswith("คำถาม: คำถามรหัส 101\nคำตอบ: ตอบข้อ 101") and text.count("คำถาม:") == 3


def test_a_faq_page_with_no_questions_says_so(web, tmp_path):
    done, _ = run([row(web, "/empty.html", kind="faq", id="faq-none")], tmp_path)
    assert done["faq-none"]["สถานะ"] == "EMPTY"


def test_links_and_addresses_are_read_as_a_person_would():
    page = "<a href='a.pdf'>เอกสาร ก</a> <a href='/b.PDF?x=1'>เอกสาร ข</a> <a href='mailto:x@y'>จดหมาย</a> <a href='#top'>บน</a> <a href='c.html'>หน้า</a>"
    links = cd.hub_links(page, "https://www.example.go.th/dir/index.html")
    assert [(l["url"], l["type"]) for l in links] == [("https://www.example.go.th/dir/a.pdf", "pdf"), ("https://www.example.go.th/b.PDF?x=1", "pdf")]
    assert cd.with_query("https://h/x.html?page_locale=th_TH&page=1", page=3, perpage=100) == "https://h/x.html?page_locale=th_TH&page=3&perpage=100"
    assert cd.jsonp('\n\n cgdCallback({"result": {"a": 1}})') == {"result": {"a": 1}} and cd.jsonp("not jsonp") == {}


def test_the_rows_asked_for_are_chosen_however_the_ids_are_separated_and_a_wrong_id_is_said(web):
    rows = [{"id": "08"}, {"id": "faq-a"}, {"id": "faq-b"}]
    assert cd.choose(rows, "08,faq-a")[0] == rows[:2] and cd.choose(rows, "08 faq-a  faq-b")[0] == rows
    assert cd.choose(rows, "")[0] == rows and cd.choose(rows, "8,faq-a") == ([rows[1]], ["8"])  # "08" read as the number 8 is told, not lost


def test_a_long_link_text_does_not_make_a_followed_document_look_bad(web, tmp_path):
    long_name = "บำเหน็จบำนาญ " + "ข้อความยาว " * 40
    hub = row(web, "/hub_long.html", kind="hub", follow="บำเหน็จ", max="1")
    done, _ = run([hub], tmp_path)
    followed = done["hub_long-01"]
    assert "ชื่อเอกสารยาวเกิน" not in followed["ข้อสังเกต"] and len(long_name) > 200


def test_the_manifest_and_the_report_say_what_to_open_by_hand(web, tmp_path):
    done, out = run([row(web, "/ok.html"), row(web, "/blocked", title="หน้าที่ถูกปิดกั้น")], tmp_path)
    cd.write_report(out, list(done.values()), "ทดสอบ")
    rows = list(csv.DictReader(open(out / "manifest.csv", encoding="utf-8-sig")))
    assert list(rows[0]) == cd.MANIFEST and {r["สถานะ"] for r in rows} == {"OK", "BLOCKED"}
    report = (out / "REPORT.md").read_text(encoding="utf-8")
    assert "ต้องเปิดด้วยเบราว์เซอร์แล้วบันทึกเอง" in report and "หน้าที่ถูกปิดกั้น" in report and web + "/blocked" in report


def test_files_saved_by_hand_get_the_same_checks_in_a_new_folder_and_the_originals_stay_as_they_are(tmp_path):
    saved = tmp_path / "saved"
    saved.mkdir()
    (saved / "a.html").write_text(PAGE, encoding="utf-8")
    (saved / "b.txt").write_text(THAI, encoding="utf-8")
    (saved / "c.pdf").write_bytes(b"<html>an error page</html>")
    sources = [{"id": "a", "title": "ข้อ ก", "url": "https://www.example.go.th/a", "kind": "html", "faq": "C99-002", "source_kind": "original", "allow": "yes", "note": ""}]
    out = cd.new_folder(tmp_path / "runs")
    done = {r["id"]: r for r in cd.ingest(saved, sources, out)}
    assert done["a"]["สถานะ"] == "OK" and done["a"]["FAQ ที่รอ"] == "C99-002" and done["a"]["หน่วยงาน (โฮสต์)"] == "www.example.go.th"
    assert done["b"]["สถานะ"] == "OK" and done["c"]["สถานะ"] == "BAD_TYPE"
    assert (saved / "a.html").read_text(encoding="utf-8") == PAGE and not list(saved.glob("*.txt.txt"))
    assert cd.new_folder(tmp_path / "runs") != out  # every run has a folder of its own


def test_thai_in_an_address_is_escaped_and_the_register_loads():
    assert cd.clean_url("https://www.cgd.go.th/ข่าว.html?page=1&x=ก") == "https://www.cgd.go.th/%E0%B8%82%E0%B9%88%E0%B8%B2%E0%B8%A7.html?page=1&x=%E0%B8%81"
    rows = cd.read_sources(cd.SOURCES)
    assert len(rows) >= 25 and len({r["id"] for r in rows}) == len(rows)
    assert {"id", "title", "url", "kind", "faq", "source_kind", "allow", "note"} <= set(rows[0])
    assert all(r["url"].startswith("https://") and r["allow"] in ("yes", "no", "approved") for r in rows)
    assert all(cd.trusted(__import__("urllib.parse").parse.urlsplit(r["url"]).hostname, cd.TRUSTED) or r["allow"] == "no" for r in rows)
