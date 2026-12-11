"""Phase 3 of docs/knowledge/QUESTION_AUDIT.md: one page an expert opens in any browser and ticks.

  audience_sheet.py [OUT.html]      (reads the library only)

Part 1: answers drawn from one side's law that do not say who they are for. Part 2: pairs of different questions
with the very same answer, where one answer may not fit. The expert's choices stay in their browser until they
press save, which makes a CSV file to send back. Nothing is changed in the library.
"""

from __future__ import annotations

import html
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from audit_questions import audit, load  # noqa: E402

PAIRS = (("C01-128", "C01-106"), ("C06-125", "C06-026"), ("C05-007", "C04-126"))
DATABASE = ROOT / "data" / "knowledge" / "knowledge.db"

AUDIENCE = (("member", "เฉพาะสมาชิก กบข."), ("non_member", "เฉพาะผู้ไม่เป็นสมาชิก"), ("both", "ใช้ได้ทั้งสองกลุ่ม"),
            ("unsure", "ไม่แน่ใจ / ต้องค้นเพิ่ม"))
FIT = (("both_ok", "ตอบตรงทั้งสองข้อ"), ("first_wrong", "ข้อแรกตอบไม่ตรง"), ("second_wrong", "ข้อที่สองตอบไม่ตรง"),
       ("both_wrong", "ไม่ตรงทั้งคู่"), ("unsure", "ไม่แน่ใจ"))

PAGE = """<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ใบตรวจสำหรับผู้เชี่ยวชาญ</title>
<style>
body{font-family:"Sarabun","Leelawadee UI",Tahoma,sans-serif;max-width:820px;margin:0 auto;padding:16px 16px 110px;
 font-size:17px;line-height:1.6;color:#1c2430;background:#f6f7f9}
h1{font-size:22px} h2{font-size:19px;margin-top:32px}
.card{background:#fff;border:1px solid #d8dde4;border-radius:10px;padding:14px 16px;margin:14px 0}
.card.done{border-color:#2e7d52;border-left-width:6px}
.q{font-weight:700} .id{color:#6b7482;font-size:14px}
pre{white-space:pre-wrap;font-family:inherit;background:#f1f3f6;padding:10px;border-radius:8px;max-height:260px;overflow:auto}
.src{font-size:14px;color:#6b7482}
label{display:inline-block;margin:6px 14px 0 0;padding:6px 4px;cursor:pointer}
input[type=text]{width:100%;box-sizing:border-box;font:inherit;padding:8px;border:1px solid #c5ccd5;border-radius:8px;margin-top:8px}
.bar{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid #d8dde4;padding:10px 16px;
 display:flex;gap:12px;align-items:center;justify-content:center;flex-wrap:wrap}
button{font:inherit;font-weight:700;background:#1f4e8c;color:#fff;border:0;border-radius:8px;padding:10px 20px;cursor:pointer}
.bar input{width:220px;margin:0}
</style></head><body>
<h1>ใบตรวจสำหรับผู้เชี่ยวชาญ — สิทธิบำเหน็จบำนาญและสวัสดิการ</h1>
<p>ใช้เวลาราว 2 ชั่วโมง ทำทีละหลายรอบได้ เครื่องจำคำตอบไว้ให้ เสร็จแล้วพิมพ์ชื่อด้านล่างและกด <b>บันทึกผล</b>
จะได้ไฟล์หนึ่งไฟล์ ส่งกลับให้ผู้ดูแลระบบ</p>
<p class="src">ข้อความคำตอบคัดจากคลังตามที่บอทแสดงอยู่ตอนนี้ ยังไม่มีผู้ใดรับรอง ถ้าเห็นว่าคำตอบผิด เขียนไว้ในช่องหมายเหตุ</p>
__BODY__
<div class="bar"><input type="text" id="who" placeholder="ชื่อผู้ตรวจ"><span id="count"></span>
<button id="save">บันทึกผล</button></div>
<script>
const KEY = "p6ri-audience-sheet";
// Some viewers allow no storage: the page must still work, it only forgets when closed.
let state = {};
try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
function store() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
const cards = [...document.querySelectorAll(".card")];
const who = document.getElementById("who");
who.value = state.who || "";
function paint() {
  let done = 0;
  for (const card of cards) {
    const picked = !!card.querySelector("input[type=radio]:checked");
    card.classList.toggle("done", picked);
    if (picked) done++;
  }
  document.getElementById("count").textContent = "ตรวจแล้ว " + done + " / " + cards.length;
}
for (const card of cards) {
  const id = card.dataset.id, kept = state[id] || {};
  for (const radio of card.querySelectorAll("input[type=radio]")) {
    radio.checked = radio.value === kept.choice;
    radio.addEventListener("change", () => keep(card));
  }
  const note = card.querySelector("input[type=text]");
  note.value = kept.note || "";
  note.addEventListener("input", () => keep(card));
}
function keep(card) {
  const picked = card.querySelector("input[type=radio]:checked");
  state[card.dataset.id] = {choice: picked ? picked.value : "", note: card.querySelector("input[type=text]").value};
  store();
  paint();
}
who.addEventListener("input", () => { state.who = who.value; store(); });
document.getElementById("save").addEventListener("click", () => {
  if (!who.value.trim()) { alert("กรุณาพิมพ์ชื่อผู้ตรวจก่อน"); who.focus(); return; }
  const cell = v => '"' + String(v).replace(/"/g, '""') + '"';
  const rows = [["part", "id", "choice", "note", "reviewer", "date"]];
  const today = new Date().toISOString().slice(0, 10);
  for (const card of cards) {
    const kept = state[card.dataset.id] || {};
    rows.push([card.dataset.part, card.dataset.id, kept.choice || "", kept.note || "", who.value.trim(), today]);
  }
  const blob = new Blob(["\\ufeff" + rows.map(r => r.map(cell).join(",")).join("\\r\\n")], {type: "text/csv"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "ผลตรวจ-" + today + ".csv";
  link.click();
});
paint();
</script></body></html>
"""


def entry(db: sqlite3.Connection, faq_id: str) -> dict:
    question = db.execute("SELECT question FROM faq_status WHERE faq_id=?", (faq_id,)).fetchone()[0]
    version, answer = db.execute("SELECT id, answer_exact FROM faq_versions WHERE faq_id=? ORDER BY version DESC",
                                 (faq_id,)).fetchone()
    sources = [f"{title} — {where}" for title, where in db.execute(
        "SELECT e.document, e.page_locator FROM faq_references r JOIN evidence e ON e.id=r.evidence_id "
        "WHERE r.faq_version_id=? ORDER BY r.display_order", (version,))]
    return {"id": faq_id, "question": question, "answer": answer, "sources": sources}


def shown(item: dict) -> str:
    e = html.escape
    sources = "".join(f'<div class="src">อ้างอิง: {e(s)}</div>' for s in item["sources"])
    return (f'<div class="q">{e(item["question"])}</div><div class="id">{e(item["id"])}</div>'
            f'<pre>{e(item["answer"])}</pre>{sources}')


def card(part: str, key: str, inner: str, options: tuple) -> str:
    radios = "".join(f'<label><input type="radio" name="{html.escape(key)}" value="{value}"> {label}</label>'
                     for value, label in options)
    return (f'<div class="card" data-part="{part}" data-id="{html.escape(key)}">{inner}<div>{radios}</div>'
            '<input type="text" placeholder="หมายเหตุ (ถ้ามี)"></div>')


def build(db_path: Path) -> tuple[str, int, int]:
    unsaid = [f["faq_id"] for f in audit(load(db_path)) if f["kind"] == "audience_not_said"]
    db = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        first = [card("audience", faq_id, shown(entry(db, faq_id)), AUDIENCE) for faq_id in unsaid]
        second = [card("fit", f"{a}+{b}", f"<p><b>ข้อแรก</b></p>{shown(entry(db, a))}<p><b>ข้อที่สอง</b></p>"
                       f"{shown(entry(db, b))}", FIT) for a, b in PAIRS]
    finally:
        db.close()
    body = (f"<h2>ส่วนที่ 1: คำตอบนี้ใช้กับใคร ({len(first)} ข้อ)</h2>" + "".join(first)
            + f"<h2>ส่วนที่ 2: สองคำถามได้คำตอบเดียวกัน ตอบตรงไหม ({len(second)} คู่)</h2>" + "".join(second))
    return PAGE.replace("__BODY__", body), len(first), len(second)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(argv[0]) if argv else ROOT / "data" / "review" / "expert_audience.html"
    page, one, two = build(DATABASE)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"{out}: {one} items, {two} pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
