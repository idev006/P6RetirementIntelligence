"""The staff's FAQ screen: a plain web page served to this computer only.

A shell: it draws what the studio engine returns and sends back what was typed.
No login: whoever can use this computer can edit. It must not be exposed to a network.
"""

from __future__ import annotations

import json
import secrets
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from pathlib import Path

from p6ri.gateway.api import Gateway
from p6ri.presentation.studio_api import StudioApi

BODY_LIMIT = 200_000
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Pattaya&display=swap');
*{box-sizing:border-box}
body{margin:0;background:#f5f6f8;color:#1c2430;font:400 18px/1.6 'Pattaya','Leelawadee UI','Noto Sans Thai',sans-serif}
button,input,textarea,select{font-family:inherit}
header{background:#16324f;color:#fff;padding:12px 24px;display:flex;gap:24px;align-items:center;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}header .brand{font-weight:700;font-size:20px}header .who{margin-left:auto}
main{max-width:960px;margin:0 auto;padding:24px}
.card{background:#fff;border:1px solid #d8dde4;border-radius:10px;padding:20px;margin-bottom:16px}
label{display:block;font-weight:700;margin:16px 0 4px}small,.hint{color:#5a6573;font-weight:400;font-size:15px}
input[type=text],input[type=date],input[type=search],textarea,select{width:100%;font:inherit;padding:10px;
 border:1px solid #aab3bf;border-radius:8px;background:#fff}
textarea{resize:vertical}
button,.button{font:inherit;font-weight:700;padding:10px 20px;border-radius:8px;border:1px solid #16324f;
 background:#fff;color:#16324f;cursor:pointer;text-decoration:none;display:inline-block}
.primary{background:#16324f;color:#fff}.good{background:#1e6b3a;border-color:#1e6b3a;color:#fff}
.danger{border-color:#a32d2d;color:#a32d2d}
:focus-visible{outline:3px solid #f0a500;outline-offset:2px}
.row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}.row>.grow{flex:1;min-width:220px}
.chip{display:inline-block;padding:2px 12px;border-radius:99px;border:1px solid #aab3bf;background:#fff;
 text-decoration:none;color:inherit;font-size:15px}.chip.on{background:#16324f;color:#fff}
table{width:100%;border-collapse:collapse}td{padding:10px 8px;border-top:1px solid #e4e8ed;vertical-align:top}
.ok{background:#e5f4ea;border-color:#1e6b3a}.error{background:#fdeaea;border-color:#a32d2d}
.warn{background:#fff6e0;border-color:#b7791f}
.preview{white-space:pre-wrap;background:#eef3f8;border-radius:8px;padding:14px}
details summary{cursor:pointer;margin-top:16px;font-weight:700}
"""
SCRIPT = """
let dirty=false;
document.querySelectorAll('form.edit').forEach(f=>{f.addEventListener('input',()=>dirty=true);
 f.addEventListener('submit',()=>dirty=false)});
window.addEventListener('beforeunload',e=>{if(dirty)e.preventDefault()});
document.querySelectorAll('[data-confirm]').forEach(b=>b.addEventListener('click',e=>{
 if(!confirm(b.dataset.confirm))e.preventDefault()}));
const more=document.getElementById('more');
if(more)more.addEventListener('click',()=>{const next=document.querySelector('.evidence[hidden]');
 if(next)next.hidden=false;if(!document.querySelector('.evidence[hidden]'))more.hidden=true});
"""
STAGE_ORDER = ("question", "no_source", "damaged_source", "test_draft", "returned", "expert_draft",
               "reviewed", "published", "withdrawn", "held")
DOCUMENT_STATUS = {"current": "รับรองแล้ว", "unreviewed": "ยังไม่ได้รับรอง",
                   "superseded": "ถูกแทนที่แล้ว", "revoked": "ยกเลิกแล้ว"}


def e(value) -> str:
    return escape(str(value), quote=True)


def page(title: str, body: str, who: str = "", notice: str = "", failed: bool = False) -> str:
    name = f'<span class="who">ผู้ใช้งาน: <b>{e(who)}</b> · <a href="/who">เปลี่ยน</a></span>' if who else ""
    flash = f'<div class="card {"error" if failed else "ok"}" role="status">{e(notice)}</div>' if notice else ""
    return (f'<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head>'
            f'<body><header><span class="brand">จัดการ FAQ</span><a href="/">รายการ</a>'
            f'<a href="/new">+ เพิ่มคำถาม</a><a href="/documents">เอกสาร</a>{name}</header>'
            f'<main>{flash}{body}</main><script>{SCRIPT}</script></body></html>')


def list_page(data: dict, q: str, stage: str) -> str:
    stages, counts = data["stages"], data["counts"]
    chips = [f'<a class="chip {"" if stage else "on"}" href="/?{urlencode({"q": q})}">ทั้งหมด '
             f'{sum(counts.values())}</a>']
    chips += [f'<a class="chip {"on" if stage == s else ""}" href="/?{urlencode({"q": q, "stage": s})}">'
              f'{e(stages[s][2:] if stages[s][:1].isdigit() else stages[s])} {counts[s]}</a>'
              for s in STAGE_ORDER if counts.get(s)]
    rows = "".join(
        f'<tr><td><a href="/faq?id={quote(r["faq_id"])}">{e(r["question"])}</a><br>'
        f'<small>{e(r["faq_id"])} · {e(r["category"])}</small></td>'
        f'<td><small>{e(stages[r["stage"]])}</small></td></tr>' for r in data["rows"][:100])
    more = (f'<p class="hint">แสดง 100 จาก {len(data["rows"])} ข้อ พิมพ์คำค้นเพื่อให้แคบลง</p>'
            if len(data["rows"]) > 100 else "")
    empty = '<p>ไม่พบข้อที่ค้นหา</p>' if not data["rows"] else ""
    return (f'<div class="card"><form method="get" action="/" class="row">'
            f'<input class="grow" type="search" name="q" value="{e(q)}" placeholder="ค้นหาคำถาม หรือรหัส" '
            f'aria-label="ค้นหา"><input type="hidden" name="stage" value="{e(stage)}">'
            f'<button class="primary">ค้นหา</button><a class="button" href="/new">+ เพิ่มคำถาม</a></form>'
            f'<p>{" ".join(chips)}</p></div><div class="card">{empty}<table>{rows}</table>{more}</div>')


def _options(pairs, chosen: str) -> str:
    return "".join(f'<option value="{e(v)}"{" selected" if v == chosen else ""}>{e(t)}</option>'
                   for v, t in pairs)


def _area(name: str, label: str, value: str, rows: int, hint: str = "") -> str:
    return (f'<label for="{name}">{label} <small>{hint}</small></label>'
            f'<textarea id="{name}" name="{name}" rows="{rows}">\n{e(value)}</textarea>')


def edit_page(data: dict, token: str, similar: list[dict] = ()) -> str:
    item = data["item"]
    new = not item.get("faq_id")
    evidence = item.get("evidence") or []
    blocks = []
    for number in range(max(len(evidence), 1) + 4):
        row = evidence[number] if number < len(evidence) else {}
        hidden = " hidden" if number >= max(len(evidence), 1) else ""
        blocks.append(
            f'<fieldset class="evidence card"{hidden}><legend>หลักฐานที่ {number + 1}</legend>'
            f'<label>เอกสาร<input type="text" list="documents" name="document" value="{e(row.get("document", ""))}"></label>'
            f'<label>หน้า / มาตรา<input type="text" name="locator" value="{e(row.get("locator", ""))}"></label>'
            f'<label>ข้อความอ้างอิง <small>คัดลอกจากเอกสารแล้ววาง</small>'
            f'<textarea name="quote" rows="4">\n{e(row.get("quote", ""))}</textarea></label></fieldset>')
    documents = "".join(f'<option value="{e(t)}">' for t in data["documents"])
    if new:
        where = ('<label for="category">หมวด</label><select id="category" name="category">'
                 + _options([("", "— เลือกหมวด —"), *((c, n) for c, n in data["categories"])],
                            item.get("category_code", "")) + "</select>")
        head = "<h2>เพิ่มคำถามใหม่</h2>"
    else:
        where = ""
        written = f' · ผู้เขียน {e(item["author"])}' if item["author"] and not item["machine"] else ""
        checked = f' · ผู้ตรวจ {e(item["reviewer"])}' if item["reviewer"] else ""
        head = (f'<h2>{e(item["question"])}</h2><p class="hint">{e(item["faq_id"])} · {e(item["category"])} · '
                f'<b>{e(item["stage_label"])}</b>{written}{checked}</p>')
        if item["machine"]:
            head += ('<div class="card warn">ข้อความนี้โปรแกรมคัดมาจากเอกสาร ยังไม่มีคนตรวจ '
                     'ตรวจและแก้ให้ถูก แล้วกด "บันทึก" ก่อน จึงให้อีกคนอนุมัติได้</div>')
    warning = ""
    if similar:
        items = "".join(f'<li><a href="/faq?id={quote(c["faq_id"])}" target="_blank">{e(c["question"])}</a></li>'
                        for c in similar)
        warning = (f'<div class="card warn">มีคำถามคล้ายกันอยู่แล้ว ตรวจก่อนว่าซ้ำหรือไม่<ul>{items}</ul>'
                   f'<label><input type="checkbox" name="confirm" value="1"> ไม่ซ้ำ บันทึกเป็นข้อใหม่</label></div>')
    form = (
        f'<form class="edit card" method="post" action="/save">{head}{warning}'
        f'<input type="hidden" name="token" value="{token}">'
        f'<input type="hidden" name="id" value="{e(item.get("faq_id", ""))}">'
        f'<input type="hidden" name="version" value="{item.get("version", 0)}">{where}'
        f'<label for="question">1. คำถาม</label><input type="text" id="question" name="question" '
        f'value="{e(item.get("question", ""))}">'
        + _area("phrasings", "คำถามแบบอื่นที่คนอาจถาม", "\n".join(item.get("phrasings", [])), 3, "บรรทัดละ 1 แบบ")
        + _area("answer", "2. คำตอบ", item.get("answer", ""), 10, "ส่งให้ผู้ใช้ตามที่พิมพ์ทุกตัวอักษร")
        + _area("key", "ประโยคสั้นที่ตอบตรงคำถาม", item.get("key", ""), 2,
                "คัดจากคำตอบมาวาง แสดงก่อน เว้นว่างได้")
        + f'<label>3. หลักฐานอ้างอิง</label><datalist id="documents">{documents}</datalist>{"".join(blocks)}'
        f'<button type="button" id="more">+ เพิ่มหลักฐาน</button>'
        f'<label for="audience">4. ใช้กับใคร</label><select id="audience" name="audience">'
        + _options(data["audiences"].items(), item.get("audience", "")) + "</select>"
        + '<details><summary>ตั้งค่าเพิ่มเติม</summary>'
        f'<label for="effective">วันที่มีผล</label><input type="date" id="effective" name="effective" '
        f'value="{e(item.get("effective", ""))}">'
        f'<label for="priority">ความสำคัญ</label><select id="priority" name="priority">'
        + _options([("1", "1 ถูกถามบ่อย"), ("2", "2 ปกติ"), ("3", "3 นานๆ ครั้ง")],
                   str(item.get("priority", 2))) + "</select>"
        + _area("spoken", "ข้อความสำหรับอ่านออกเสียง", item.get("spoken", ""), 3, "เว้นว่างได้")
        + '</details><p><button class="primary">บันทึก</button></p></form>')
    return form + ("" if new else _preview(item) + _actions(item, token))


def _preview(item: dict) -> str:
    if not item["answer"]:
        return ""
    return (f'<div class="card"><h3>ผู้ใช้จะเห็น <small>(ฉบับที่บันทึกล่าสุด)</small></h3>'
            f'<div class="preview">{e(item["key"] or item["answer"])}</div></div>')


def _actions(item: dict, token: str) -> str:
    def button(action: str, text: str, style: str, confirm: str = "") -> str:
        ask = f' data-confirm="{e(confirm)}"' if confirm else ""
        return (f'<form method="post" action="/{action}"><input type="hidden" name="token" value="{token}">'
                f'<input type="hidden" name="id" value="{e(item["faq_id"])}">'
                f'<input type="hidden" name="version" value="{item["version"]}">'
                f'<button class="{style}"{ask}>{text}</button></form>')

    stage, shown = item["stage"], []
    if stage == "held":
        shown.append(button("restore", "นำกลับมาใช้", "good"))
    else:
        if stage in ("expert_draft", "returned", "test_draft"):
            shown.append(button("approve", "อนุมัติ (ผู้ตรวจ)", "good"))
        if stage == "expert_draft":
            shown.append(button("return", "ส่งกลับแก้", ""))
        if stage == "reviewed":
            shown.append(button("publish", "เผยแพร่ให้ผู้ใช้", "good", "เผยแพร่คำตอบนี้ให้ผู้ใช้จริง?"))
        shown.append(button("remove", "เลิกใช้ข้อนี้", "danger", "เลิกใช้ข้อนี้? บอทจะไม่ตอบ (กู้คืนได้)"))
    return f'<div class="card row">{"".join(shown)}</div>'


def documents_page(rows: list[dict], token: str) -> str:
    body = "".join(
        f'<tr><td>{e(d["title"])}</td><td><small>{e(DOCUMENT_STATUS.get(d["status"], d["status"]))}</small></td><td>'
        + ("" if d["status"] == "current" else
           f'<form method="post" action="/certify"><input type="hidden" name="token" value="{token}">'
           f'<input type="hidden" name="id" value="{e(d["id"])}"><button data-confirm="ยืนยันว่าท่านตรวจแล้วว่า '
           f'เอกสารนี้เป็นฉบับปัจจุบัน?">รับรอง</button></form>') + "</td></tr>" for d in rows)
    return ('<div class="card"><h2>เอกสารอ้างอิง</h2><p class="hint">คำตอบจะเผยแพร่ได้เมื่อเอกสารที่อ้างถึง'
            f'ได้รับการรับรองว่าเป็นฉบับปัจจุบัน (หัวหน้าผู้ตรวจเป็นผู้รับรอง)</p><table>{body}</table></div>')


def who_page(token: str, back: str) -> str:
    return (f'<form class="card" method="post" action="/who"><h2>ท่านชื่ออะไร</h2><p class="hint">ใช้บันทึกว่าใคร'
            f'เขียนและใครตรวจ ผู้เขียนกับผู้ตรวจต้องเป็นคนละคน</p><input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="back" value="{e(back)}"><input type="text" name="name" required autofocus '
            f'aria-label="ชื่อ"><p><button class="primary">เริ่มใช้งาน</button></p></form>')


def create_server(gateway: Gateway, role: str, port: int, token: str = "", static: Path | None = None,
                  title: str = "") -> ThreadingHTTPServer:
    token = token or secrets.token_urlsafe(24)  # a page from elsewhere cannot post to us
    api = StudioApi(gateway, role, token, static, title)

    def call(command: str, **payload) -> dict:
        return gateway.execute(command, payload, role=role)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:  # names and content stay out of the console
            pass

        def _local(self) -> bool:
            """Refuse other host names, so that a web site cannot reach us through DNS."""
            return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}",
                                                    f"localhost:{self.server.server_port}")

        def _cookie(self, name: str) -> str:
            found = SimpleCookie(self.headers.get("Cookie", "")).get(name)
            return unquote(found.value) if found else ""

        def _send(self, body: str, status: int = 200) -> None:
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
                             "font-src https://fonts.gstatic.com; script-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Set-Cookie", "flash=; Max-Age=0; Path=/")
            self.end_headers()
            self.wfile.write(data)

        def _raw(self, response: tuple) -> None:
            status, kind, data, headers = response
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def _go(self, where: str, notice: str = "", failed: bool = False, name: str = "") -> None:
            self.send_response(303)
            self.send_header("Location", where)
            if notice:
                self.send_header("Set-Cookie", f"flash={quote(('!' if failed else '+') + notice)}; Path=/; SameSite=Strict")
            if name:
                self.send_header("Set-Cookie", f"who={quote(name)}; Path=/; Max-Age=31536000; SameSite=Strict")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _show(self, title: str, body: str, notice: str = "", failed: bool = False) -> None:
            flash = self._cookie("flash")
            if flash and not notice:
                notice, failed = flash[1:], flash.startswith("!")
            self._send(page(title, body, self._cookie("who"), notice, failed))

        def do_GET(self) -> None:
            if not self._local():
                return self._send("forbidden", 403)
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path.startswith("/api/"):
                return self._raw(api.get(url.path, query, self._cookie("who")))
            if url.path == "/app" or url.path.startswith("/app/"):
                return self._raw(api.static(url.path))
            if url.path == "/who" or not self._cookie("who"):
                back = "/" if url.path == "/who" else self.path
                return self._show("ชื่อผู้ใช้งาน", who_page(token, back))
            if url.path == "/":
                result = call("studio.list", q=query.get("q", ""), stage=query.get("stage", ""))
                return self._show("รายการ FAQ", list_page(result["data"], query.get("q", ""), query.get("stage", "")))
            if url.path in ("/new", "/faq"):
                result = call("studio.get", id=query.get("id", "") if url.path == "/faq" else "")
                if result["kind"] == "error":
                    return self._go("/", result["text"], failed=True)
                return self._show("แก้ไข FAQ", edit_page(result["data"], token))
            if url.path == "/documents":
                return self._show("เอกสาร", documents_page(call("studio.documents")["data"]["documents"], token))
            return self._send("not found", 404)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if not self._local() or not 0 < length <= BODY_LIMIT:
                return self._send("forbidden", 403)
            if self.path.startswith("/api/"):
                try:
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    assert isinstance(body, dict)
                except (ValueError, AssertionError):
                    return self._raw((400, "text/plain; charset=utf-8", b"bad request", {}))
                return self._raw(api.post(urlsplit(self.path).path, body, self._cookie("who"),
                                          self.headers.get("X-Token", "")))
            form = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
            one = {k: v[0] for k, v in form.items()}
            if not secrets.compare_digest(one.get("token", ""), token):
                return self._go("/", "หน้านี้เก่าแล้ว กรุณาทำรายการอีกครั้ง", failed=True)
            action = urlsplit(self.path).path.strip("/")
            if action == "who":
                back = one.get("back", "/")
                safe = back.startswith("/") and not back.startswith("//") and back.isprintable()
                return self._go(back if safe else "/", name=one.get("name", "").strip()[:60])
            by = self._cookie("who")
            if action == "save":
                return self._save(form, one, by)
            if action in ("approve", "return", "publish", "remove", "restore", "certify"):
                result = call(f"studio.{action}", id=one.get("id", ""), version=one.get("version", ""), by=by)
                where = "/documents" if action == "certify" else f"/faq?id={quote(one.get('id', ''))}"
                return self._go(where, result["text"], failed=result["kind"] == "error")
            return self._send("not found", 404)

        def _save(self, form: dict, one: dict, by: str) -> None:
            evidence = [{"document": d, "locator": p, "quote": q} for d, p, q in
                        zip(form.get("document", []), form.get("locator", []), form.get("quote", []))]
            fields = ("id", "version", "category", "question", "phrasings", "answer", "key", "spoken",
                      "audience", "effective", "priority")
            payload = {k: one.get(k, "") for k in fields}
            similar = []
            if not payload["id"] and not one.get("confirm") and payload["question"]:
                found = call("retrieval.search", q=payload["question"])["candidates"]
                similar = [c for c in found if c["score"] >= 0.6][:3]
            result = None if similar else call("studio.save", by=by, evidence=json.dumps(evidence), **payload)
            if result and result["kind"] != "error":
                return self._go(f"/faq?id={quote(result['data']['id'])}", result["text"])
            # Show the page again with what was typed, so that nothing is lost.
            data = call("studio.get", id=payload["id"])["data"]
            typed = payload | {"faq_id": payload["id"], "version": payload["version"] or 0,
                               "category_code": payload["category"], "evidence": [x for x in evidence if any(x.values())],
                               "phrasings": payload["phrasings"].splitlines()}
            data["item"] = (data.get("item") or {}) | typed
            body = edit_page(data, token, similar)
            self._show("แก้ไข FAQ", body, result["text"] if result else "ยังไม่ได้บันทึก", failed=True)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
