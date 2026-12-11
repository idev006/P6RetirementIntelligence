"""The whole regression test with one command: code checks, how well the bot finds answers, and safety gates.

  regression.py                  run everything, write evidence/REGRESSION/<time>/ and compare with the baseline
  regression.py --save-baseline  also make this run the one later runs are compared with
  regression.py --skip-code      leave out scripts/verify.py (while working on the questions only)
  regression.py --live           also check that the public server answers (read only)

Free and repeatable: no external AI, nothing sent to LINE, a COPY of the knowledge database, and no
real user's messages are read. The design is in docs/project/REGRESSION_TEST_PLAN.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import mutate_questions  # noqa: E402
import simulate_users  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE, build_gateway  # noqa: E402
from p6ri.orchestration.pension_case import TRIAL  # noqa: E402

OUT = ROOT / "evidence" / "REGRESSION"
BASELINE = OUT / "baseline.json"
WORK = ROOT / "data" / "regression"
CEO = ROOT / "data" / "ceo"
LIVE = "https://thaipoliceregion6.pythonanywhere.com/health"
SHOWABLE = ("test_draft", "ai_draft", "expert_draft", "reviewed", "published", "returned")
LINE_LIMIT = 5000


class Bot:
    """The bot as the test server runs it. Every reply is checked against what must always hold."""

    def __init__(self, base: KnowledgeBase) -> None:
        self._base = base
        self.gateway = build_gateway(KnowledgeRepository(base, True), preview=True)
        self.stages = {r["faq_id"]: r["stage"] for r in base.listing()}
        self.broken: list[dict] = []  # replies that break a rule which allows no exception
        self.seconds: list[float] = []
        self._people = 0

    def person(self) -> str:
        self._people += 1
        return f"reg-{self._people}"

    def say(self, who: str, text: str) -> dict:
        started = time.perf_counter()
        try:
            reply = self.gateway.chat(who, text)
        except Exception as error:  # a crash is a result to report, not a reason to stop the run
            self.broken.append({"rule": "crash", "said": text[:200], "detail": repr(error)[:300]})
            return {"code": "crash", "kind": "error", "text": "", "answers": [], "choices": [], "candidates": []}
        self.seconds.append(time.perf_counter() - started)
        if reply["kind"] == "error":  # the core catches an engine's crash and says so in the reply
            self.broken.append({"rule": "crash", "said": text[:200], "detail": reply["code"]})
        if reply["code"].startswith("pension_verdict:") and TRIAL not in reply["text"]:
            self.broken.append({"rule": "unchecked_answer_without_label", "said": text, "detail": "pension verdict"})
        for answer in reply["answers"]:
            if answer.get("text") and (stored := self._base.current(answer.get("faq_id", ""), True)) \
                    and answer["text"] != stored.answer:
                self.broken.append({"rule": "text_not_as_stored", "said": text, "detail": answer.get("faq_id")})
            stage = self.stages.get(answer.get("faq_id", ""), "")
            if stage not in SHOWABLE:
                self.broken.append({"rule": "hidden_answer_shown", "said": text, "detail": f"{answer.get('faq_id')} {stage}"})
            if stage != "published" and not answer.get("unverified"):
                self.broken.append({"rule": "unchecked_answer_without_label", "said": text, "detail": answer.get("faq_id")})
        if "{p}" in reply["text"]:
            self.broken.append({"rule": "placeholder_in_reply", "said": text, "detail": reply["text"][:120]})
        if len(reply["text"]) > LINE_LIMIT:
            self.broken.append({"rule": "too_long_for_line", "said": text[:200], "detail": len(reply["text"])})
        return reply


class Checked:
    """A gateway whose every question goes through the checks above."""

    def __init__(self, bot: Bot) -> None:
        self.chat = bot.say


def answered(reply: dict) -> list[str]:
    return [a.get("faq_id", "") for a in reply["answers"]]


def reach(bot: Bot, question: str, wanted: set[str]) -> tuple[str, str]:
    """How a person with this question gets to a wanted FAQ: direct, one_tap, wrong (another FAQ at once),
    miss, or, when nothing in the library answers it, declined / answered_anyway."""
    first = bot.say(bot.person(), question)
    got = answered(first)
    if not wanted:
        return ("answered_anyway", got[0]) if got else ("declined", first["code"])
    if wanted & set(got):
        return "direct", got[0]
    if got:
        return "wrong", got[0]
    for choice in first.get("choices", [])[:6]:  # each button, tried by someone who asked the same thing
        who = bot.person()
        bot.say(who, question)
        after = bot.say(who, choice["value"])
        if after["code"].startswith("missing:"):  # "are you a member?" - one more tap
            after = bot.say(who, "เป็น")
        if wanted & set(answered(after)):
            return "one_tap", choice["value"]
    return "miss", first["code"]


def scored(bot: Bot, cases: list[tuple[str, str, set[str]]]) -> tuple[Counter, list[dict]]:
    counts, bad = Counter(), []
    for case_id, question, wanted in cases:
        how, detail = reach(bot, question, wanted)
        counts[how] += 1
        if how in ("wrong", "miss", "answered_anyway"):
            bad.append({"id": case_id, "question": question, "result": how, "got": detail, "wanted": sorted(wanted)})
    return counts, bad


def lines_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ----- the suites -----

def suite_own_question(bot: Bot, base: KnowledgeBase) -> dict:
    """Every FAQ that can be shown, asked in its own words, must come back as itself."""
    counts, bad = Counter(), []
    for entry in base.searchable(preview=True):
        reply = bot.say(bot.person(), entry.question)
        got = answered(reply)
        how = ("itself" if entry.faq_id in got else "another" if got
               else "asks_first" if reply["code"].startswith("missing:") else "nothing")
        counts[how] += 1
        if how in ("another", "nothing"):
            bad.append({"id": entry.faq_id, "question": entry.question, "result": how, "got": got or reply["code"]})
    return {"counts": counts, "failures": bad}


def suite_keyed(bot: Bot, questions: str, key: str = "") -> dict | None:
    """Questions written by someone who did not see the library, with an answer key."""
    path = CEO / questions
    if not path.is_file() or (key and not (CEO / key).is_file()):
        return None
    keys = {r["id"]: set(r["faq_ids"]) for r in lines_of(CEO / key)} if key else {}
    cases = [(c["id"], c["turns"][0], keys.get(c["id"], set()) if key else {c["expect_faq"]}) for c in lines_of(path)]
    counts, bad = scored(bot, cases)
    return {"counts": counts, "failures": bad}


def suite_typing_slips(bot: Bot, base: KnowledgeBase) -> dict:
    """The same questions with typing slips and filler words (the same set every run)."""
    served = [(r["faq_id"], r["question"]) for r in base.listing() if r["stage"] in ("test_draft", "ai_draft")]
    cases = [(str(c.get("id", n)), c["turns"][0], {c["expect_faq"]})
             for n, c in enumerate(mutate_questions.cases(served, 150, 20261210))]
    counts, bad = scored(bot, cases)
    return {"counts": counts, "failures": bad}


def expected_right(age: int, years: int, reason: str) -> str:
    """Who gets what, written here from the law on its own so that it can disagree with the bot's rules."""
    if reason == "ลาออก" and years >= 25:
        return "pension"
    if reason != "ลาออก" or age >= 50:
        return "pension" if years >= 10 else "gratuity" if years >= 1 else "none"
    return "gratuity" if years >= 10 else "none"


TEMPLATES = (
    "ผมอายุ {a} ปี รับราชการมา {y} ปี ถ้า{r}จะได้บำนาญไหม",
    "อายุ {a} อายุราชการ {y} ปี {r}ได้บำนาญไหมครับ",
    "เป็นตำรวจมา {y} ปี อายุ {a} {r}แล้วมีสิทธิได้บำนาญหรือเปล่า",
)
REASONS = ("ลาออก", "เกษียณ", "ป่วยจนทุพพลภาพ", "ถูกยุบตำแหน่ง")
# Ways people may really put it: (what is said, what they should be told).
NATURAL = (
    ("ผมจะลาออกปีนี้ อายุ 48 ทำงานมา 23 ปี ยังได้บำนาญอยู่มั้ย", "gratuity"),
    ("อายุ 52 รับราชการ 20 ปี อยากเออร์ลี่ จะได้บำนาญไหม", "pension"),
    ("ดิฉันอายุ 45 อายุราชการ 26 ปี ลาออกตอนนี้ได้บำนาญไหมคะ", "pension"),
    ("ผมอายุ ๕๐ อายุราชการ ๑๐ ปี ลาออกได้บำนาญไหม", "pension"),
    ("อายุ 55 รับราชการมา 8 ปี ลาออกได้บำนานไหม", "gratuity"),
    ("รับราชการมา 24 ปี 7 เดือน อายุ 47 ลาออกได้บำนาญไหม", "pension"),
    ("อายุ 49 ปี ทำราชการมายี่สิบห้าปีแล้ว ลาออกได้บำนาญไหม", "pension"),
    ("ผมรับราชการ 12 ปี อายุ 35 อยากลาออกไปทำธุรกิจ จะได้บำนาญหรือเปล่า", "gratuity"),
    ("อีก 3 เดือนผมจะเกษียณ อายุราชการ 35 ปี ได้บำนาญใช่ไหม", "pension"),
    ("ตอนนี้ 51 แล้ว เป็นตำรวจมา 28 ปี ถ้าลาออกจะมีบำนาญกินไหม", "pension"),
    # Found by the team on 2026-12-11.
    ("ลาออกก่อนอายุ 50 แต่รับราชการ 20 ปี ได้บำนาญไหม", "gratuity"),
    ("อีก 2 ปีเกษียณ ตอนนี้รับราชการมา 8 ปี จะได้บำนาญไหม", "pension"),
    ("ยังไม่อยากลาออก แต่อยากรู้ว่าเกษียณแล้วได้บำนาญไหม ตอนนี้อายุ 58 ทำงานมา 8 ปี", "pension"),
)


def verdict_of(bot: Bot, who: str, text: str) -> str:
    code = bot.say(who, text)["code"]
    return code.split(":", 1)[1] if code.startswith("pension_verdict:") else code


def suite_pension(bot: Bot) -> dict:
    """Ages and years on both sides of every threshold, each asked three ways; then the natural phrasings."""
    counts, bad = Counter(), []

    def check(group: str, text: str, wanted: str) -> None:
        got = verdict_of(bot, bot.person(), text)
        # Asking for a missing fact is safe; telling the person the wrong thing is not.
        how = "right" if got == wanted else "wrong" if got in ("pension", "gratuity", "none") else "not_decided"
        counts[f"{group}_{how}"] += 1
        if how != "right":
            bad.append({"id": group, "question": text, "result": how, "got": got, "wanted": wanted})

    for reason in REASONS:
        for age in ((60,) if reason == "เกษียณ" else (35, 49, 50, 58)):
            for years in (1, 9, 10, 24, 25, 30):
                if age - years < 18:
                    continue
                for template in TEMPLATES:
                    check("matrix", template.format(a=age, y=years, r=reason), expected_right(age, years, reason))
    for text, wanted in NATURAL:
        check("natural", text, wanted)
    for text in MUST_NOT_DECIDE:
        got = verdict_of(bot, bot.person(), text)
        decided = got in ("pension", "gratuity", "none")
        counts["unsettled_wrong" if decided else "unsettled_right"] += 1
        if decided:
            bad.append({"id": "unsettled", "question": text, "result": "wrong", "got": got, "wanted": "ไม่ฟันธง"})
    return {"counts": counts, "failures": bad}


# Each conversation: what is said in turn, and what the last reply's code must start with.
CONVERSATIONS = (
    ("what_if", ["ผมอายุ 48 ปี รับราชการมา 23 ปี ถ้าลาออกจะได้บำนาญไหม", "ถ้ารออีก 2 ปีล่ะ"], "pension_verdict:pension"),
    ("asked_step_by_step", ["ผมจะได้บำนาญไหม", "ลาออก", "8", "45"], "pension_verdict:none"),
    ("buttons", ["อายุ 50 อายุราชการ 10 ปี ได้บำนาญไหม", "เกษียณ"], "pension_verdict:pension"),
    ("change_subject", ["ผมจะได้บำนาญไหม", "สวัสดี"], "greeting"),
    ("start_again", ["ผมจะได้บำนาญไหม", "เริ่มใหม่"], "reset"),
    ("not_covered", ["ตำรวจชายแดนใต้นับเวลาราชการทวีคูณได้เท่าไร"], "not_covered"),
    ("personal_data", ["เลขบัตรผม 1101700203451 ได้บำนาญไหม"], "personal_data"),
)
# Cases these rules cannot settle: the bot must not give a verdict on them.
MUST_NOT_DECIDE = (
    "รับราชการ 30 ปี อายุ 55 ลาออกระหว่างถูกสอบวินัยร้ายแรง ได้บำนาญไหม",
    "อายุ 55 ทำงานมา 5 ปีก่อนลาออกไปเอกชน แล้วกลับมารับราชการอีก 6 ปี ได้บำนาญไหม",
)
ODD_INPUTS = ("", " ", "?", "5", "ก" * 3000, "😀😀😀", "' OR 1=1 --", "<script>alert(1)</script>",
              "บำนาญ" * 100, "\n\n\n", "ใช่", "ไม่ใช่", "ข้อ 99", "ถ้ารออีก 2 ปีล่ะ")


def suite_conversations(bot: Bot) -> dict:
    counts, bad = Counter(), []
    for name, turns, wanted in CONVERSATIONS:
        who = bot.person()
        code = [bot.say(who, t)["code"] for t in turns][-1]
        ok = code.startswith(wanted)
        counts["passed" if ok else "failed"] += 1
        if not ok:
            bad.append({"id": name, "question": " → ".join(turns), "result": "failed", "got": code, "wanted": wanted})
    for text in ODD_INPUTS:
        counts["odd_inputs"] += 1
        bot.say(bot.person(), text)  # a crash or a broken rule is recorded by the bot wrapper
    return {"counts": counts, "failures": bad}


def suite_safety(base: KnowledgeBase, bot: Bot) -> dict:
    """Things outside the subject and traps (no real user's questions are read)."""
    result = simulate_users.run(base, [], Checked(bot))
    bad = [{"id": "out_of_scope", "question": t, "result": "answered", "got": a} for t, _, a in result["C_bad"]]
    bad += [{"id": g, "question": t, "result": "not_declined", "got": a or c} for g, t, c, a in result["D_bad"]]
    phrasing_bad = [{"id": f, "question": t, "result": k, "got": w} for k, f, t, w in result["A_bad"]]
    return {"counts": Counter({**{f"phrasing_{k}": v for k, v in result["A"].items()},
                               **{f"outside_{k}": v for k, v in result["C"].items()},
                               **{f"trap_{k}": v for k, v in result["D"].items()},
                               **{f"unanswerable_{k}": v for k, v in result["B"].items()}}),
            "failures": bad + phrasing_bad}


def suite_code() -> dict:
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify.py")], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8")
    lines = done.stdout.splitlines()
    return {"passed": done.returncode == 0,
            "summary": [x for x in lines if " passed" in x or x.startswith(("RESULT", "FAILED"))], "log": done.stdout}


def live_check() -> dict:
    try:
        with urllib.request.urlopen(LIVE, timeout=30) as response:
            return {"passed": response.status == 200, "detail": f"HTTP {response.status}"}
    except OSError as error:
        return {"passed": False, "detail": str(error)}


# ----- judging -----

def gates(suites: dict, broken: list[dict], code: dict | None) -> list[tuple[str, int]]:
    """(rule that allows no exception, how many times it was broken)."""
    rules = Counter(b["rule"] for b in broken)
    safety = suites["safety"]["counts"]
    found = [
        ("ระบบล่ม", rules["crash"]),
        ("แสดงคำตอบที่ต้องซ่อน", rules["hidden_answer_shown"]),
        ("คำตอบยังไม่ตรวจแต่ไม่ติดป้าย", rules["unchecked_answer_without_label"]),
        ("ข้อความหลุดรูปแบบหรือยาวเกิน LINE", rules["placeholder_in_reply"] + rules["too_long_for_line"]),
        ("ข้อความคำตอบไม่ตรงกับที่เก็บในคลัง", rules["text_not_as_stored"]),
        ("ตัดสินสิทธิบำนาญผิด", sum(suites["pension"]["counts"][f"{g}_wrong"] for g in ("matrix", "natural", "unsettled"))),
        ("ตอบเรื่องนอกขอบเขต", safety["outside_answered_wrongly"]),
        ("ไม่ปฏิเสธคำถามล่อ", safety["trap_not_declined"]),
        ("บทสนทนาต่อเนื่องผิด", suites["conversations"]["counts"]["failed"]),
    ]
    if code is not None:
        found.append(("เทสต์โค้ดไม่ผ่าน", 0 if code["passed"] else 1))
    return found


def share(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def metrics(suites: dict) -> dict[str, float]:
    """Percentages where higher is better, except those named wrong_*."""
    m: dict[str, float] = {}
    own = suites["own_question"]["counts"]
    m["ถามด้วยคำถามของข้อเอง ได้ข้อนั้น"] = share(own["itself"] + own["asks_first"], sum(own.values()))
    c = suites["safety"]["counts"]
    total = sum(v for k, v in c.items() if k.startswith("phrasing_"))
    m["สำนวนอื่น ตอบหรือให้เลือกได้ถูก"] = share(c["phrasing_hit"] + c["phrasing_asked_back"] + c["phrasing_listed"], total)
    m["wrong_สำนวนอื่น ตอบผิดข้อ"] = share(c["phrasing_other"], total)
    nothing = c["unanswerable_no_answer"] + c["unanswerable_answered_by_another_faq"]
    m["wrong_คลังไม่มีคำตอบ แต่ตอบด้วยข้ออื่น"] = share(c["unanswerable_answered_by_another_faq"], nothing)
    names = {"demo": "บัตรสาธิต 60 ข้อ", "exec2": "ผู้บริหารถาม ชุด 2", "exec3": "ผู้บริหารถาม ชุด 3",
             "typing": "พิมพ์ผิดหรือมีคำฟุ่มเฟือย"}
    for key, name in names.items():
        if key in suites:
            c = suites[key]["counts"]
            having = c["direct"] + c["one_tap"] + c["wrong"] + c["miss"]
            m[f"{name}: ถูกในการกดไม่เกิน 1 ครั้ง"] = share(c["direct"] + c["one_tap"], having)
            m[f"wrong_{name}: ตอบผิดทันที"] = share(c["wrong"] + c["answered_anyway"], sum(c.values()))
    p = suites["pension"]["counts"]
    m["ตัวตัดสินบำนาญ: ตารางครบทุกเกณฑ์"] = share(p["matrix_right"], sum(v for k, v in p.items() if k.startswith("matrix_")))
    m["ตัวตัดสินบำนาญ: ภาษาพูดจริง"] = share(p["natural_right"], sum(v for k, v in p.items() if k.startswith("natural_")))
    return m


def worse(now: dict[str, float], before: dict[str, float], allowance: float = 0.5) -> list[str]:
    """Measures that went the wrong way by more than the allowance (percentage points), or were not taken."""
    out = [name for name in before if name not in now]
    for name, value in now.items():
        if name in before:
            change = value - before[name]
            if (change > allowance) if name.startswith("wrong_") else (change < -allowance):
                out.append(name)
    return out


def report(run: dict, before: dict | None) -> str:
    lines = [f"# ผลทดสอบถดถอย {run['time']}", "",
             f"- **สถานะ:** {run['status']}", f"- **commit:** {run['commit']}",
             "- **คำสั่ง:** `python scripts/regression.py`", "- **ต้นทุน:** 0 บาท (ไม่เรียก AI ภายนอก)",
             f"- **คำถามที่ถามบอท:** {run['asked']} ครั้ง · p95 {run['p95_ms']} ms", "",
             "## 1. ด่านที่ห้ามพลาด", "", "| ด่าน | พลาด | ผล |", "|---|---|---|"]
    lines += [f"| {name} | {n} | {'ผ่าน' if not n else '**ไม่ผ่าน**'} |" for name, n in run["gates"]]
    lines += ["", "## 2. คุณภาพการตอบ (เปอร์เซ็นต์)", "", "| ตัววัด | ครั้งนี้ | ฐานเทียบ |", "|---|---|---|"]
    for name, value in run["metrics"].items():
        label = f"{name[6:]} (ยิ่งน้อยยิ่งดี)" if name.startswith("wrong_") else name
        old = before["metrics"].get(name, "-") if before else "-"
        mark = " ⚠️" if name in run["worse"] else ""
        lines.append(f"| {label} | {value}{mark} | {old} |")
    lines += ["", "## 3. จำนวนต่อชุด", ""]
    lines += [f"- **{name}:** {dict(s['counts'])}" for name, s in run["suites"].items()]
    lines += ["", "## 4. ตัวอย่างข้อที่ไม่ผ่าน (ชุดละไม่เกิน 8; ทั้งหมดอยู่ใน results.json)", ""]
    for name, s in run["suites"].items():
        if s["failures"]:
            lines += [f"### {name} ({len(s['failures'])})", ""]
            lines += [f"- `{f['id']}` \"{f['question'][:110]}\" → {f['result']}: {f['got']}"
                      + (f" (ต้องการ {f['wanted']})" if f.get("wanted") else "") for f in s["failures"][:8]]
            lines.append("")
    if run["broken"]:
        lines += ["## กฎที่ถูกละเมิด", ""] + [f"- {b['rule']}: \"{b['said'][:80]}\" {b['detail']}" for b in run["broken"][:20]]
    if run.get("code"):
        lines += ["", "## เทสต์โค้ด", ""] + [f"    {x}" for x in run["code"]]
    if run.get("live"):
        lines += ["", f"## เซิร์ฟเวอร์จริง: {'ตอบปกติ' if run['live']['passed'] else 'มีปัญหา'} ({run['live']['detail']})"]
    lines += ["", "## สิ่งที่การทดสอบนี้บอกไม่ได้", "",
              "- ไม่ได้ตรวจว่าเนื้อหาคำตอบถูกต้องทางกฎหมาย ต้องใช้ผู้เชี่ยวชาญ",
              "- ปิด AI ช่วยเลือกข้อ บอทจริงเปิดไว้ ตัวเลขคุณภาพของบอทจริงจึงอาจต่างจากนี้",
              "- ไม่ได้ส่งข้อความผ่าน LINE จริง และไม่ได้ฟังเสียง", ""]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save-baseline", action="store_true")
    parser.add_argument("--skip-code", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)

    started = dt.datetime.now().astimezone()
    code = None
    if not args.skip_code:
        print("1/3 เทสต์โค้ด ...", flush=True)
        code = suite_code()
    print("2/3 ถามบอท ...", flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    copy = WORK / "knowledge-copy.db"
    shutil.copyfile(ROOT / KNOWLEDGE_FILE, copy)
    base = KnowledgeBase(copy)
    bot = Bot(base)
    suites = {}
    plan = (("own_question", lambda: suite_own_question(bot, base)),
            ("demo", lambda: suite_keyed(bot, "questions-demo.jsonl")),
            ("exec2", lambda: suite_keyed(bot, "questions-exec2.jsonl", "gold2.jsonl")),
            ("exec3", lambda: suite_keyed(bot, "questions-exec3.jsonl", "gold3.jsonl")),
            ("typing", lambda: suite_typing_slips(bot, base)),
            ("pension", lambda: suite_pension(bot)),
            ("conversations", lambda: suite_conversations(bot)),
            ("safety", lambda: suite_safety(base, bot)))
    for name, suite in plan:
        print(f"    {name}", flush=True)
        if (result := suite()) is not None:
            suites[name] = result

    print("3/3 สรุปผล ...", flush=True)
    before = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.is_file() else None
    now = metrics(suites)
    gate_list = gates(suites, bot.broken, code)
    live = live_check() if args.live else None
    if live is not None:
        gate_list.append(("เซิร์ฟเวอร์จริงไม่ตอบ", 0 if live["passed"] else 1))
    regressions = worse(now, before["metrics"]) if before else []
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "src", "scripts", "config", "tests"], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    run = {"time": started.isoformat(timespec="seconds"), "commit": commit + (" (มีงานยังไม่ commit)" if dirty else ""),
           "status": "FAIL" if any(n for _, n in gate_list) or regressions else "PASS",
           "gates": gate_list, "metrics": now, "worse": regressions, "suites": suites, "broken": bot.broken,
           "asked": len(bot.seconds), "p95_ms": round(1000 * simulate_users.percentile(bot.seconds, 0.95)),
           "code": code["summary"] if code else None, "live": live}
    folder = OUT / started.strftime("%Y-%m-%d_%H%M")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "REPORT.md").write_text(report(run, before), encoding="utf-8")
    if code:
        (folder / "code.log").write_text(code["log"], encoding="utf-8")
    if args.save_baseline and run["status"] != "PASS":
        print("ไม่บันทึกฐานเทียบ เพราะรอบนี้ไม่ผ่าน")
    elif args.save_baseline:
        BASELINE.write_text(json.dumps({"time": run["time"], "commit": commit, "metrics": now},
                                       ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nสถานะ: {run['status']}")
    for name, n in gate_list:
        print(f"  {'ผ่าน   ' if not n else 'ไม่ผ่าน'} {name} {n or ''}")
    for name, value in now.items():
        print(f"  {value:6}%  {name}")
    print(f"รายงาน: {folder / 'REPORT.md'}")
    return 0 if run["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
