"""Run every POC check that can run on this computer and write the evidence report.

  run_poc.py    writes evidence/POC-RUN/REPORT.md; exit code 1 if any check fails

Statuses are PASS, FAIL, BLOCKED (needs an account, approval or people) and NOT_RUN
(not built or not done). A POC is PASS only if all of its checks pass. Content used by
the tests is synthetic. ssot/poc.yaml is not modified.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import shutil
import sqlite3
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

PASS, FAIL, BLOCKED, NOT_RUN = "PASS", "FAIL", "BLOCKED", "NOT_RUN"


def t(text: str) -> tuple[str, list[str]]:
    """'file:name,name;file:name' -> pytest checks."""
    names = []
    for group in text.split(";"):
        module, functions = group.split(":")
        names += [f"test_{module}::test_{f}" for f in functions.split(",")]
    return ("tests", names)


def blocked(reason):
    return (BLOCKED, reason)


def todo(reason):
    return (NOT_RUN, reason)


PLAN: dict[str, list[tuple[str, tuple]]] = {
    "P00 Research and governance": [
        ("official docs, license, traceability", t("validate_ssot:repository_registers_have_no_errors,committed_report_is_current")),
        ("agency approval register", blocked("รอการอนุมัติของหน่วยงาน (K-011)"))],
    "P01 Cloudflare sandbox": [
        ("deploy health, CPU", todo("ทำแล้วรอบก่อน ดู evidence/P01 (ไม่ได้รันซ้ำในรอบนี้)")),
        ("D1/R2 CRUD", blocked("ยังไม่อนุมัติสร้าง D1/R2"))],
    "P02 LINE and ingress": [
        ("raw and invalid signatures", t("line_webhook:signature_matches_rfc4231_vector,invalid_signature_stores_nothing,signature_covers_raw_bytes,oversized_body,malformed_body")),
        ("dedupe and redelivery", t("line_webhook:redelivery_is_deduplicated,duplicate_inside_one_batch;line_bot:redelivery_is_answered_once")),
        ("reply timing, real LINE messages (this computer and tunnel)", ("real", "reply_timing")),
        ("OCI authentication", blocked("ยังไม่มีบัญชี OCI"))],
    "P03 Knowledge studio": [
        ("CRUD, versions, many references", t("knowledge_db:expert_spreadsheet_import_never_publishes,history_cannot_be_edited_even_with_sql")),
        ("publish and withdraw", t("knowledge_db:nothing_reaches_users_before_a_release,release_is_refused,removal_and_hold,superseded_document_holds_what_cites_it,reviewer_differs_and_latest_decision_counts")),
        ("studio screen and user tasks", todo("ยังไม่มีหน้าจอ และยังไม่มีผู้เชี่ยวชาญทดลอง"))],
    "P04 Deterministic response gate": [
        ("exact approved text and citations", t("core:multiple_answers_keep_their_own_references,change_after_approval_is_never_delivered,unverified_evidence_is_never_delivered")),
        ("missing conditions", t("core:matching_fact_unlocks_answer,known_mismatch_wins_over_missing_fact")),
        ("stale, or held as disputed (no automatic conflict detection)", t("core:effective_date_boundaries;knowledge_db:superseded_document_holds_what_cites_it,removal_and_hold")),
        ("calculator refusal", t("use_cases:use_case"))],
    "P05 OpenRouter baseline": [
        ("structured output, negatives, privacy (mock)", t("openrouter:request_limits_choices_and_denies_data_collection,only_valid_choices_are_trusted,ai_is_not_called_for_exact_match_or_personal_data")),
        ("compare 5 eligible models", todo("เทียบจริงแล้วเพียงบางโมเดล ดู evidence/POC-QA/AI_BENCHMARK.md"))],
    "P06 Context engine": [
        ("10/50/100 turns, isolation, token growth", t("poc_gaps:long_dialogue_keeps_facts_and_what_ai_receives_does_not_grow")),
        ("switch, correction, hypothetical, reset", t("conversation:correction_replaces_the_fact,hypothetical_statement_is_not_stored,reset_forgets_facts_and_pending_question,new_question_drops_the_pending_one,users_do_not_share_state")),
        ("model switch", t("poc_gaps:changing_the_model_mid_dialogue_loses_nothing"))],
    "P07 OCI local inference": [("ARM64 FastText/E5", blocked("ยังไม่มีบัญชี OCI"))],
    "P08 Hybrid benchmark": [("local offload vs baseline", blocked("ยังไม่อนุมัติดาวน์โหลดโมเดลค้นด้วยความหมาย และไม่มี OCI"))],
    "P09 Budget and privacy": [
        ("parallel reservations", t("budget:parallel_reservations_never_exceed_the_limit,limit_from_the_configuration_registry_does_not_deadlock")),
        ("price ceiling, retries, credit exhausted", t("budget:unapproved_or_disabled_model_cannot_be_used,reservation_is_released_only_when_certainly_not_billed,no_call_when_the_budget_or_ledger_is_unavailable;openrouter:network_failure_returns_none_after_one_attempt")),
        ("redaction", t("durable:personal_data_never_reaches_the_database,message_text_and_token_are_erased_after_processing;use_cases:personal_data_never_enters_state")),
        ("provider allowlist", blocked("รอรายชื่อผู้ให้บริการที่อนุมัติ (D-03)"))],
    "P10 40 UC release evaluation": [
        ("40 UC on synthetic data", t("use_cases:use_case,suite_covers_every_use_case,suite_uses_the_ssot_wording_verbatim")),
        ("golden 1000 with independent labels", blocked("ต้องมีผู้ติดป้ายอิสระและคำตอบรับรอง (K-012)"))],
    "P11 PDF evidence fidelity": [
        ("quote and answer found in the source text (real documents)", ("real", "exact_text")),
        ("page numbers, scanned or garbled files", blocked("ต้องให้ผู้เชี่ยวชาญตรวจกับหน้าต้นฉบับ"))],
    "P12 Reliability, security, load": [
        ("auth, isolation, secret scan, recovery", t("check_secrets:detects;theme:role_cannot_be_claimed_in_payload_or_chat;durable:unanswered_messages_are_recovered_or_expired,concurrent_session_write_is_detected")),
        ("10,000 requests from 8 senders, one engine turn at a time, no AI", ("real", "load")),
        ("simultaneous messages of one user", t("poc_gaps:simultaneous_messages_of_one_user_all_get_a_reply")),
        ("100k volume, OCI loss, D1 quota, security test", blocked("ต้องมีทรัพยากรจริงและการอนุมัติ"))],
    "P13 Backup, recovery, handover": [
        ("local backup, restore elsewhere, release rollback", t("poc_gaps:backup_restores_to_a_new_place_with_the_same_answers;knowledge_db:new_draft_does_not_change_what_users_see_and_rollback_restores")),
        ("D1/R2 restore, rebuild OCI, operator walkthrough", blocked("ยังไม่มีทรัพยากรและผู้ดูแล"))],
    "P14 Portability": [
        ("PT-01 core outside Workers", t("core:shell_session_runs_headless")),
        ("PT-02 local AI outside Oracle", blocked("ยังไม่มีโมเดลในเครื่อง")),
        ("PT-03 switch AI provider without state loss", t("poc_gaps:changing_the_model_mid_dialogue_loses_nothing")),
        ("PT-04 export/import database (SQLite file)", t("poc_gaps:backup_restores_to_a_new_place_with_the_same_answers")),
        ("PT-05 PDF SHA-256", ("real", "sha256")),
        ("PT-06 preserve conversation state", t("durable:conversation_and_dedupe_survive_a_restart")),
        ("PT-07 switch DB backend", blocked("ยังไม่อนุมัติสร้าง D1")),
        ("PT-08 40 UC on alternate runtime", todo("ยังไม่ได้รันบน Workers")),
        ("PT-09 rebuild from Git (tests on a fresh clone)", ("real", "clone")),
        ("PT-10 failed migration rolls back", t("poc_gaps:failed_migration_leaves_the_database_as_it_was"))],
    "P15 Orchestrator": [
        ("ORC-P-01 dispatch", t("core:engine_plugs_into_core,duplicate_command_is_rejected")),
        ("ORC-P-02 dependency rules", t("check_imports:repository_respects_boundaries,detects_violation")),
        ("ORC-P-03 replace local AI", blocked("ยังไม่มีโมเดลในเครื่อง")),
        ("ORC-P-04 switch provider mid-dialogue", t("poc_gaps:changing_the_model_mid_dialogue_loses_nothing")),
        ("ORC-P-05 Oracle outage fallback", blocked("ยังไม่มี OCI (ทดสอบเพียง AI ภายนอกล่ม)")),
        ("ORC-P-06 concurrent budget", t("budget:parallel_reservations_never_exceed_the_limit")),
        ("ORC-P-07 duplicate event", t("line_bot:redelivery_is_answered_once")),
        ("ORC-P-08 recover interrupted work", t("durable:unanswered_messages_are_recovered_or_expired,uncertain_delivery_is_not_resent")),
        ("ORC-P-09 trace correlation (one process)", t("poc_gaps:one_request_id_follows_the_request_and_logs_hold_no_user_text")),
        ("ORC-P-10 alternate host (Ubuntu on WSL)", ("real", "cross_host")),
        ("ORC-P-11 replay 40 UC", t("use_cases:use_case"))],
    "P16 Central configuration": [
        ("CFG-P-01 change approved model", t("config:ai_follows_the_configuration")),
        ("CFG-P-02 toggle local AI", blocked("ยังไม่มีโมเดลในเครื่อง")),
        ("CFG-P-03 enforce budget change", t("budget:limit_from_the_configuration_registry_does_not_deadlock")),
        ("CFG-P-04 context token policy", todo("ยังไม่มีค่าตั้งเรื่อง token ของบริบท")),
        ("CFG-P-05 reject conflicting settings", t("config:unsafe_values_are_refused")),
        ("CFG-P-06 version and rollback", t("config:publish_audit_rollback_and_shared_effect")),
        ("CFG-P-07 export/import", t("config:export_import_round_trip_has_no_secrets")),
        ("CFG-P-08 cross-host (Ubuntu on WSL)", ("real", "cross_host")),
        ("CFG-P-09 RBAC negative", t("config:changes_need_system_admin;theme:only_system_admin_may_change")),
        ("CFG-P-10 concurrent change", t("config:concurrent_publish_is_refused")),
        ("CFG-P-11 secret leakage", t("config:export_import_round_trip_has_no_secrets")),
        ("CFG-P-12 nontechnical usability", blocked("ต้องมีหน้าจอและผู้ใช้จริง"))],
    "P17 Resource management": [
        ("RES-P-01 OCI CPU/RAM/disk", blocked("ยังไม่มีบัญชี OCI (อ่านค่าเครื่องนี้ได้แล้ว)")),
        ("RES-P-02 Cloudflare quota", blocked("ยังไม่ได้เชื่อมต่อบัญชี แสดงเป็น UNKNOWN")),
        ("RES-P-03 OpenRouter billed cost against our ledger (real)", ("real", "billing")),
        ("RES-P-04 model status", t("resources:missing_voice_model_and_missing_backup_are_critical")),
        ("RES-P-05 resource exhaustion", t("resources:exhaustion_is_raised_to_the_top")),
        ("RES-P-06 load/unload safe drain", t("resources:the_model_can_be_unloaded_safely_and_loads_again")),
        ("RES-P-07 alert delivery", todo("เตือนบนหน้าจอผู้ดูแลได้ ยังไม่มีช่องส่งออกที่อนุมัติ")),
        ("RES-P-08 recovery/failover (speech process)", t("voice:the_speech_process_answers_line_by_line_and_failures_leave_text_only;resources:the_model_can_be_unloaded_safely_and_loads_again")),
        ("RES-P-09 cross-host traces", todo("ยังมีเครื่องให้บริการเครื่องเดียว")),
        ("RES-P-10 monitoring overhead", t("resources:collecting_costs_little")),
        ("RES-P-11 provider swap", t("resources:a_source_can_be_replaced_without_touching_the_centre_and_gaps_are_named")),
        ("RES-P-12 nontechnical dashboard usability", blocked("ต้องมีผู้ใช้จริงทดลอง"))],
}


def run(*command: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def pytest_results() -> dict[str, list[bool]]:
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "junit.xml"
        run(sys.executable, "-m", "pytest", "-q", f"--junitxml={report}")
        results: dict[str, list[bool]] = {}
        for case in ET.parse(report).iter("testcase"):
            module = case.get("classname", "").split(".")[-1]
            ok = not any(child.tag in ("failure", "error", "skipped") for child in case)
            results.setdefault(f"{module}::{case.get('name', '').split('[')[0]}", []).append(ok)
    return results


def judge(names: list[str], results: dict[str, list[bool]]) -> tuple[str, str]:
    missing = [n for n in names if n not in results]
    if missing:
        return FAIL, f"ไม่พบเทสต์: {', '.join(missing)}"
    cases = [ok for n in names for ok in results[n]]
    return (PASS if all(cases) else FAIL), f"{sum(cases)}/{len(cases)} กรณี"


def check_exact_text() -> tuple[str, str]:
    from p6ri.adapters.knowledge_db import KnowledgeBase
    from p6ri.composition import KNOWLEDGE_FILE
    from review_packet import document_texts, exact_text_problems

    if not (ROOT / KNOWLEDGE_FILE).is_file():
        return NOT_RUN, "ไม่มีฐานความรู้ในเครื่องนี้"
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    out_of_use = {r["faq_id"] for r in base.listing() if r["stage"] in ("held", "withdrawn")}
    items = base.review_items()
    served = [i for i in items if i["faq_id"] not in out_of_use]
    problems = exact_text_problems(served, document_texts(ROOT / "data" / "documents"))
    return (FAIL if problems else PASS), (f"ข้อที่ใช้ตอบ {len(served)} ข้อ ปัญหา {len(problems)} "
                                          f"(ไม่นับข้อที่พักไว้ {len(items) - len(served)} ข้อ)")


def check_sha256() -> tuple[str, str]:
    index_file = ROOT / "data" / "documents" / "index.json"
    if not index_file.is_file():
        return NOT_RUN, "ไม่มีเอกสารในเครื่องนี้"
    index = json.loads(index_file.read_text(encoding="utf-8"))
    def original(name: str) -> Path:
        pdf = index_file.parent / f"{name}.pdf"
        return pdf if pdf.is_file() else index_file.parent / f"{name}-ai-knowledge.md"

    bad = [k for k, v in index.items() if not original(k).is_file()
           or hashlib.sha256(original(k).read_bytes()).hexdigest() != v["sha256"]]
    return (FAIL if bad else PASS), f"{len(index)} ไฟล์, ไม่ตรง {len(bad)}"


def check_clone() -> tuple[str, str]:
    """Tests the committed tree, with this environment's packages (no reinstall)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        target = Path(folder) / "clone"
        if run("git", "clone", "-q", str(ROOT), str(target)).returncode:
            return FAIL, "clone ไม่สำเร็จ"
        done = run(sys.executable, "-m", "pytest", "-q", cwd=target)
        summary = (done.stdout.strip().splitlines() or ["?"])[-1]
    return (PASS if done.returncode == 0 else FAIL), summary


def check_load() -> tuple[str, str]:
    """Local capacity only: real knowledge database, durable sessions, no network, no AI."""
    from concurrent.futures import ThreadPoolExecutor

    from p6ri.adapters.sqlite_store import Database, SqliteSessions
    from p6ri.composition import KNOWLEDGE_FILE, BangkokClock, build_gateway, open_knowledge

    if not (ROOT / KNOWLEDGE_FILE).is_file():
        return NOT_RUN, "ไม่มีฐานความรู้ในเครื่องนี้"
    questions = json.loads((ROOT / "docs/project/poc_questions.json").read_text(encoding="utf-8"))
    texts = [c["q"] for c in questions["dev"]]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        sessions = SqliteSessions(Database(Path(folder) / "load.db"), BangkokClock())
        gateway = build_gateway(open_knowledge(str(ROOT / KNOWLEDGE_FILE), preview=True),
                                preview=True, sessions=sessions)

        def one(number: int) -> tuple[bool, float]:
            started = time.perf_counter()
            reply = gateway.chat(f"load-{number % 500}", texts[number % len(texts)])
            return reply["kind"] != "error", (time.perf_counter() - started) * 1000

        began = time.perf_counter()
        with ThreadPoolExecutor(max_workers=8) as pool:
            done = list(pool.map(one, range(10_000)))
        seconds = time.perf_counter() - began
    errors = sum(not ok for ok, _ in done)
    times = sorted(ms for _, ms in done)
    note = (f"ผิดพลาด {errors}/10000, {10_000 / seconds:.0f} คำขอ/วินาที, "
            f"p50 {times[5000]:.0f} ms, p95 {times[9500]:.0f} ms, สูงสุด {times[-1]:.0f} ms")
    return (PASS if errors == 0 else FAIL), note


def check_reply_timing() -> tuple[str, str]:
    """From storing a LINE message to LINE accepting the reply, as recorded by the running bot."""
    state = ROOT / "data" / "state" / "p6ri.db"
    if not state.is_file():
        return NOT_RUN, "ไม่มีฐานสถานะในเครื่องนี้"
    connection = sqlite3.connect(f"file:{state.as_posix()}?mode=ro", uri=True)
    try:
        rows = connection.execute("SELECT o.updated - i.received, i.redelivery FROM outbox o JOIN "
                                  "inbox i USING(event_id) WHERE o.status='sent'").fetchall()
    finally:
        connection.close()
    seconds = sorted(s for s, redelivered in rows if not redelivered)
    if len(seconds) < 10:
        return NOT_RUN, f"มีข้อความจริงเพียง {len(seconds)} ข้อ"
    note = (f"{len(seconds)} ข้อ: กลาง {seconds[len(seconds) // 2]:.2f} s, "
            f"p95 {seconds[int(len(seconds) * .95)]:.2f} s, ช้าสุด {seconds[-1]:.2f} s")
    return (PASS if seconds[-1] < 60 else FAIL), note  # a LINE reply token lasts about a minute


def check_cross_host() -> tuple[str, str]:
    """Export settings here, import them on Linux, and compare settings and replies."""
    if not shutil.which("wsl"):
        return NOT_RUN, "เครื่องนี้ไม่มี Linux ให้ทดสอบ"
    with tempfile.TemporaryDirectory(dir=ROOT / "data" if (ROOT / "data").is_dir() else ROOT) as folder:
        exported = Path(folder) / "settings.json"
        here = run(sys.executable, "-X", "utf8", "scripts/portability_smoke.py", "export", str(exported))
        there = run("wsl", "-d", "Ubuntu", "--cd", str(ROOT), "--", "python3",
                    "scripts/portability_smoke.py", "import", exported.relative_to(ROOT).as_posix())
    if here.returncode or there.returncode:
        return FAIL, (there.stderr or here.stderr).strip().splitlines()[-1][:120]
    a, b = json.loads(here.stdout), json.loads(there.stdout)
    same = (a["settings"], a["replies"]) == (b["settings"], b["replies"])
    return (PASS if same else FAIL), (f"{a['system']} {a['python']} กับ {b['system']} {b['python']}: "
                                      f"ค่าตั้งและคำตอบ{'ตรงกัน' if same else 'ไม่ตรงกัน'}")


def check_billing() -> tuple[str, str]:
    from p6ri.adapters.openrouter import billed_this_month, load_api_key
    from p6ri.adapters.sqlite_store import Database
    from p6ri.composition import BangkokClock, budget_ledger

    try:
        billed = billed_this_month(load_api_key(ROOT))
    except Exception as error:
        return NOT_RUN, f"อ่านยอดจากผู้ให้บริการไม่ได้ ({type(error).__name__})"
    ours = budget_ledger(Database(ROOT / "data" / "state" / "p6ri.db"), BangkokClock()).used()
    note = (f"ผู้ให้บริการ {billed:.4f} USD, บัญชีเรา {ours:.4f} USD, ต่าง {billed - ours:.4f} "
            "(บัญชีเริ่มนับหลังใช้ไปแล้วราว 0.027 ดู evidence/POC-QA/COMPLIANCE_D01_D04.md; "
            "ยังไม่ได้เทียบส่วนที่เพิ่มก่อนและหลังเรียกใช้จริง)")
    return (PASS if billed - ours <= 0.001 else FAIL), note


REAL = {"exact_text": check_exact_text, "sha256": check_sha256, "clone": check_clone,
        "load": check_load, "reply_timing": check_reply_timing, "cross_host": check_cross_host,
        "billing": check_billing}


def overall(statuses: list[str]) -> str:
    for status in (FAIL, BLOCKED, NOT_RUN):
        if status in statuses:
            return status
    return PASS


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    results = pytest_results()
    summary, details, counts = [], [], dict.fromkeys((PASS, FAIL, BLOCKED, NOT_RUN), 0)
    for poc, checks in PLAN.items():
        rows = []
        for name, (kind, value) in checks:
            if kind == "tests":
                status, note = judge(value, results)
            elif kind == "real":
                status, note = REAL[value]()
            else:
                status, note = kind, value
            counts[status] += 1
            rows.append((name, status, note))
        passed = sum(s == PASS for _, s, _ in rows)
        summary.append(f"| {poc} | {overall([s for _, s, _ in rows])} | {passed}/{len(rows)} |")
        details += [f"\n### {poc}", "| การตรวจ | ผล | หลักฐาน/เหตุผล |", "|---|---|---|"]
        details += [f"| {n} | {s} | {note} |" for n, s, note in rows]
    commit = run("git", "rev-parse", "--short", "HEAD").stdout.strip()
    dirty = " (มีงานยังไม่ commit)" if run("git", "status", "--porcelain").stdout.strip() else ""
    cases = [ok for values in results.values() for ok in values]
    report = "\n".join([
        "# ผลรัน POC ในเครื่อง", "",
        f"- เวลา: {datetime.now(timezone.utc).isoformat(timespec='seconds')} · commit `{commit}`{dirty}",
        f"- สภาพแวดล้อม: {platform.system()} {platform.release()}, Python {platform.python_version()}",
        "- คำสั่ง: `.venv/Scripts/python.exe scripts/run_poc.py` · ค่าใช้จ่าย 0 (ไม่เรียก API)",
        f"- เทสต์ทั้งหมด: {sum(cases)}/{len(cases)} ผ่าน",
        f"- รายการตรวจ: {', '.join(f'{k} {v}' for k, v in counts.items())}",
        "- PASS หมายถึงผ่านเฉพาะขอบเขตของการตรวจนั้น ข้อมูลในเทสต์เป็นข้อมูลสมมติ",
        "- สถานะใน `ssot/poc.yaml` ยังไม่เปลี่ยน", "",
        "| POC | สถานะรวม | การตรวจที่ผ่าน |", "|---|---|---|", *summary, *details, ""])
    output = ROOT / "evidence" / "POC-RUN" / "REPORT.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8", newline="\n")
    print("\n".join(summary), counts, f"tests {sum(cases)}/{len(cases)}", sep="\n")
    return 1 if counts[FAIL] else 0


if __name__ == "__main__":
    raise SystemExit(main())
