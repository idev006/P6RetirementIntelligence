"""End-to-end automated test of what a LINE user would get, without a phone.

  e2e_line.py [--validate] [--report]

A simulated phone posts signed webhooks to the real HTTP server and reads the reply messages
the bot would send. It uses the local knowledge database, approved audio and the current
settings; sessions are temporary and nothing is sent to LINE. --validate also asks LINE to
check every message object (no message is delivered). AI is off: results are repeatable.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.audio_catalog import AudioCatalog  # noqa: E402
from p6ri.adapters.config_store import SqliteConfigStore  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.adapters.line_api import LineClient, LineConfig, load_line_config  # noqa: E402
from p6ri.adapters.sqlite_store import Database, SqliteQuestions, SqliteSessions  # noqa: E402
from p6ri.composition import (AUDIO_FOLDER, DATABASE_FILE, KNOWLEDGE_FILE, BangkokClock,  # noqa: E402
                              build_gateway, build_line_bot)
from p6ri.gateway.line import signature_of  # noqa: E402
from p6ri.infrastructure.webhook_server import PATH, create_server  # noqa: E402
from p6ri.presentation.line import CLOSED  # noqa: E402
from p6ri.presentation.view import UNVERIFIED  # noqa: E402

TESTER, SECRET, BASE = "U" + "0" * 32, "e2e-secret", "https://e2e.test"


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


class Reply:
    def __init__(self, status: int, messages: list) -> None:
        self.status, self.messages = status, [m if isinstance(m, dict) else {"type": "text", "text": m}
                                              for m in messages]
        texts: list[str] = []
        self.buttons: list[str] = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "text":
                    texts.append(node["text"])
                if node.get("type") in ("message",) and "label" in node:
                    self.buttons.append(node["text"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        for message in self.messages:
            walk(message.get("contents", message) if message["type"] == "flex" else message)
            walk(message.get("quickReply", {}))
        self.text = "\n".join(texts)
        self.audio = [m for m in self.messages if m["type"] == "audio"]
        self.buttons = list(dict.fromkeys(self.buttons))


class Phone:
    def __init__(self, folder: Path, catalog: AudioCatalog, repository) -> None:
        self.sent: list = []
        self.questions = SqliteQuestions(Database(folder / "q.db"), BangkokClock())
        gateway = build_gateway(repository, preview=True, audio=catalog, questions=self.questions,
                                config_store=SqliteConfigStore(Database(ROOT / DATABASE_FILE)),
                                sessions=SqliteSessions(Database(folder / "s.db"), BangkokClock()))
        bot = build_line_bot(folder, gateway, LineConfig(SECRET, "unused", (TESTER,)),
                             lambda token, messages: self.sent.append(messages), audio_url=BASE, identities=self.questions)
        self.server = create_server(bot.receive, bot.process, port=0, audio=catalog.read)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.number = 0

    def say(self, text: str, user: str = TESTER, event: str = "", secret: str = SECRET) -> Reply:
        self.number += 1
        event = event or f"event-{self.number}"
        body = json.dumps({"events": [{
            "type": "message", "webhookEventId": event, "timestamp": self.number, "replyToken": event,
            "source": {"type": "user", "userId": user}, "message": {"type": "text", "text": text}}]},
            ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.url + PATH, data=body, method="POST", headers={
            "x-line-signature": signature_of(secret.encode(), body)})
        before = len(self.sent)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        self.server.pending.join()
        return Reply(status, self.sent[-1] if len(self.sent) > before else [])

    def fetch(self, audio: dict) -> bytes:
        with urllib.request.urlopen(audio["originalContentUrl"].replace(BASE, self.url), timeout=10) as r:
            return r.read()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def run(validate: bool) -> tuple[list[tuple[str, str, bool]], int]:
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    repository = KnowledgeRepository(base, preview=True)
    catalog = AudioCatalog(ROOT / KNOWLEDGE_FILE, ROOT / AUDIO_FOLDER)
    client = LineClient(load_line_config(ROOT).access_token) if validate else None
    answers = {e.question: (lambda f: f.key or f.answer)(repository.get_current(e.faq_id))
               for e in repository.entries()}  # what the first reply shows
    non_members = {e.question for e in repository.entries() if any(
        c.field == "gpf_member" and c.allowed == ("no",)
        for c in repository.get_current(e.faq_id).conditions)}
    results: list[tuple[str, str, bool]] = []
    validated, invalid = 0, []

    def check(area: str, name: str, ok: bool) -> None:
        results.append((area, name, bool(ok)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        phone = Phone(Path(folder), catalog, repository)
        original_say = phone.say

        def say(text: str, **options) -> Reply:
            nonlocal validated
            reply = original_say(text, **options)
            if reply.messages:
                shape_ok = len(reply.messages) <= 5 and all(
                    len(m.get("text", "")) <= 5000 for m in reply.messages)
                if not shape_ok:
                    invalid.append(f"{text}: too many or too long messages")
                if client:
                    try:
                        client.validate(reply.messages)
                        validated += 1
                    except Exception as error:  # LINE says why a message is refused
                        invalid.append(f"{text}: {type(error).__name__}")
            return reply

        blocked = say("สวัสดี")
        check("ความยินยอม", "ก่อนยินยอมใช้งานไม่ได้ และไม่มีการบันทึก",
              "หากยินยอม" in blocked.text and blocked.buttons == ["ยินยอม", "ไม่ยินยอม"]
              and phone.questions.history() == [])
        refused = say("ไม่ยินยอม")
        check("ความยินยอม", "ไม่ยินยอมแล้วยังใช้งานไม่ได้",
              "ใช้งานระบบนี้ไม่ได้" in refused.text and "หากยินยอม" in say("บำนาญคืออะไร").text)
        check("ความยินยอม", "กดยินยอมแล้วใช้งานได้", "เริ่มถามได้เลย" in say("ยินยอม").text)
        greeting = say("สวัสดี")
        check("ทักทาย", "ตอบพร้อมปุ่มหัวข้อ", greeting.status == 200 and len(greeting.buttons) >= 3)
        check("เสียง", "คำทักทายมีเสียงที่ดึงได้", greeting.audio and len(phone.fetch(greeting.audio[0])) > 1000)
        check("ประวัติ", "บันทึกคำถามและคำตอบหลังยินยอม",
              [r[3] for r in phone.questions.history()] == ["ยินยอม", "สวัสดี"]
              and phone.questions.history()[1][4] and phone.questions.history()[1][1] == TESTER)

        question = "รับราชการกี่ปีจึงมีสิทธิได้บำนาญ"
        asked = say(question)
        check("เสียง", "คำถามกลับมีเสียง", asked.audio)
        answered = say("เป็น")
        check("ตอบ", "ได้คำตอบตรงตัวพร้อมอ้างอิงและคำเตือน",
              squash(answers[question]) in squash(answered.text) and "อ้างอิง 1:" in answered.text
              and UNVERIFIED in answered.text)
        drafts_read = SqliteConfigStore(Database(ROOT / DATABASE_FILE)).history()
        drafts_read = bool(drafts_read) and drafts_read[-1]["values"].get("voice.test_drafts", False)
        check("เสียง", "ร่างที่ยังไม่ตรวจมีเสียงได้เฉพาะเมื่อเปิดอ่านร่าง (D-14)",
              drafts_read or not answered.audio)
        suggestions = [b for b in answered.buttons if b in answers]
        check("แนะนำ", "มีปุ่มคำถามที่เกี่ยวข้องและระบุในข้อความ",
              suggestions and all(s in answered.text for s in suggestions))
        names = [item["action"]["label"] for m in answered.messages for item in
                 m.get("quickReply", {}).get("items", [])] + re.findall(r'"label": "([^"]*)"',
                 json.dumps(answered.messages, ensure_ascii=False))
        check("แนะนำ", "ชื่อปุ่มไม่ถูกตัดกลางคำ", names and all(len(n) <= 20 for n in names))
        if suggestions:
            tapped = say(suggestions[0])
            check("แนะนำ", f"กดปุ่ม \"{suggestions[0][:30]}\" ได้ข้อนั้น",
                  squash(answers[suggestions[0]]) in squash(tapped.text))

        calculated = say("แล้วคำนวณยังไง")
        check("บริบท", "ถามต่อว่าคำนวณยังไง ได้วิธีคำนวณบำนาญ",
              squash(answers["วิธีคำนวณบำนาญคำนวณอย่างไร"]) in squash(calculated.text))
        check("บริบท", "ขอหลักฐานได้ของข้อล่าสุด", "อ้างอิง 1:" in say("ขอหลักฐาน").text)
        other = say("แล้วบำเหน็จล่ะ")
        check("บริบท", "แล้วบำเหน็จล่ะ ได้วิธีคำนวณบำเหน็จ",
              squash(answers["วิธีคำนวณบำเหน็จคำนวณอย่างไร"]) in squash(other.text))

        say("ปิดเสียง")
        check("เสียง", "ปิดเสียงแล้วไม่มีเสียง", not say("สวัสดี").audio)
        say("เปิดเสียง")
        check("เสียง", "เปิดเสียงแล้วกลับมามีเสียง", say("สวัสดี").audio)

        outside = say("วันนี้ฝนตกไหม")
        check("ขอบเขต", "เรื่องนอกขอบเขตไม่ตอบเนื้อหา", "อ้างอิง" not in outside.text and outside.buttons)
        private = say("เลขบัตรผม 1 1111 11111 11 1 ได้บำนาญไหม")
        check("ความเป็นส่วนตัว", "เตือนและไม่ทวนเลข", "อย่าส่ง" in private.text and "1111" not in private.text)

        replies = len(phone.sent)
        say("สวัสดี", event="same-event")
        say("สวัสดี", event="same-event")
        check("ความทนทาน", "ข้อความส่งซ้ำตอบครั้งเดียว", len(phone.sent) == replies + 1)
        forged = say("สวัสดี", secret="wrong")
        check("ความปลอดภัย", "ลายเซ็นผิดถูกปฏิเสธ", forged.status != 200 and not forged.messages)
        stranger = say("สวัสดี", user="U" + "9" * 32)
        check("ความปลอดภัย", "คนนอกรายชื่อทดสอบไม่ถึงระบบ", stranger.text == CLOSED)

        # Every item the bot may answer, asked by its own question by a new user each time who
        # is a member or not as the item requires.
        wrong = []
        for number, (text, answer) in enumerate(answers.items()):
            say("เริ่มใหม่")
            reply = say(text)
            if "สมาชิก กบข. หรือไม่" in reply.text:
                reply = say("ไม่เป็น" if text in non_members else "เป็น")
            if squash(answer) not in squash(reply.text) and "ยาวเกิน" not in reply.text:
                wrong.append(text)
        check("ทุกข้อ", f"ถามครบ {len(answers)} ข้อ ได้คำตอบของข้อนั้น (พลาด {len(wrong)})", not wrong)
        phone.close()
    check("รูปแบบ", f"ข้อความทุกชุดอยู่ในข้อจำกัด{f' และ LINE ยอมรับ {validated} ชุด' if client else ''}",
          not invalid)
    for line in (invalid + wrong)[:5]:
        print("  detail:", line)
    return results, len(answers)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    results, items = run("--validate" in argv)
    passed = sum(ok for _, _, ok in results)
    table = "\n".join(f"| {area} | {name} | {'PASS' if ok else '**FAIL**'} |" for area, name, ok in results)
    print(f"{passed}/{len(results)} checks passed, {items} FAQ served")
    print(table)
    if "--report" in argv:
        report = f"""# ทดสอบอัตโนมัติเส้นทาง LINE (ไม่ใช้โทรศัพท์)

- เวลา: {datetime.now(timezone.utc).isoformat(timespec='seconds')}
- คำสั่ง: `scripts/e2e_line.py {' '.join(a for a in argv if a != '--report')}`
- ใช้ฐานความรู้ เสียงที่อนุมัติ และค่าตั้งจริงในเครื่อง; session ชั่วคราว; ปิด AI; ไม่ส่งข้อความไป LINE
- ผล: **{passed}/{len(results)} ผ่าน** · FAQ ที่บอทตอบได้ {items} ข้อ (ร่างทดสอบยังไม่ผ่านผู้เชี่ยวชาญ)
- **ไม่ครอบคลุม:** การแสดงผลและเล่นเสียงบนแอป LINE จริง, เครือข่ายจาก LINE มาถึงเครื่อง,
  และความถูกต้องของเนื้อหากฎหมาย

| ด้าน | การตรวจ | ผล |
|---|---|---|
{table}
"""
        target = ROOT / "evidence" / "POC-E2E" / "REPORT.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(report, encoding="utf-8", newline="\n")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
