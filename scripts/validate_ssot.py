"""Validate ssot/*.yaml and generate docs/project/TRACEABILITY.md.

ERROR = broken register (exit 1). GAP = weak traceability that needs a human decision.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "project" / "TRACEABILITY.md"


def load(root: Path = ROOT) -> dict:
    def read(name: str) -> dict:
        return yaml.safe_load((root / "ssot" / name).read_text(encoding="utf-8"))

    return {
        "requirements": read("requirements.yaml")["requirements"],
        "use_cases": read("use_cases.yaml")["cases"],
        "pocs": read("poc.yaml")["pocs"],
        "architecture": read("architecture.yaml"),
        "architecture_md": (root / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8"),
        "adr_files": sorted(p.stem for p in (root / "docs" / "adr").glob("ADR-*.md")),
    }


def errors(ssot: dict) -> list[str]:
    out: list[str] = []
    reqs = {r["id"]: r for r in ssot["requirements"]}
    pocs = {p["id"]: p for p in ssot["pocs"]}
    for name in ("requirements", "use_cases", "pocs"):
        counts = Counter(item["id"] for item in ssot[name])
        out += [f"{name}: duplicate id {i}" for i, n in counts.items() if n > 1]

    for req in ssot["requirements"]:
        out += [f"{req['id']}: unknown POC {p}" for p in req["poc_ids"] if p not in pocs]
    for case in ssot["use_cases"]:
        out += [f"{case['id']}: unknown requirement {r}" for r in case["requirements"] if r not in reqs]
        out += [f"{case['id']}: unknown POC {p}" for p in case["poc_ids"] if p not in pocs]
        linked = {p for r in case["requirements"] if r in reqs for p in reqs[r]["poc_ids"]}
        out += [f"{case['id']}: POC {p} not linked from its requirements"
                for p in case["poc_ids"] if p not in linked]

    # Subtests must match between the POC register and the architecture document.
    documented = dict(re.findall(r"^((?:PT|ORC-P|CFG-P|RES-P)-\d\d): (.+?)\s*$",
                                 ssot["architecture_md"], re.MULTILINE))
    registered = {s["id"]: s["test"] for p in ssot["pocs"] for s in p.get("subtests", [])}
    out += [f"{i}: subtest differs between poc.yaml and ARCHITECTURE.md"
            for i in sorted(documented.keys() | registered.keys())
            if documented.get(i) != registered.get(i)]

    for key in ("configuration_groups", "resource_groups"):
        for group in ssot["architecture"][key]:
            if f"{group['id']}: {group['name']}" not in ssot["architecture_md"]:
                out.append(f"{group['id']}: differs between architecture.yaml and ARCHITECTURE.md")
    return out


def gaps(ssot: dict) -> list[str]:
    out: list[str] = []
    used = {r for c in ssot["use_cases"] for r in c["requirements"]}
    # R16 onwards are covered by the cross_cutting_requirements note in use_cases.yaml.
    missing = [r["id"] for r in ssot["requirements"] if "adr" not in r and r["id"] not in used]
    if missing:
        out.append(f"ไม่มี use case อ้างถึง: {', '.join(missing)}")

    groups: dict[str, set[tuple]] = {}
    sizes: Counter = Counter()
    for case in ssot["use_cases"]:
        groups.setdefault(case["group"], set()).add((tuple(case["requirements"]), tuple(case["poc_ids"])))
        sizes[case["group"]] += 1
    blanket = [g for g, mappings in groups.items() if len(mappings) == 1 and sizes[g] > 1]
    if blanket:
        out.append(f"จับคู่แบบยกกลุ่ม (ทุกข้อในกลุ่มเหมือนกัน): {', '.join(blanket)}")

    for adr in ssot["architecture"]["approved_adrs"]:
        if adr not in ssot["adr_files"]:
            out.append(f"{adr} อนุมัติแล้วแต่ไม่มีไฟล์ใน docs/adr")
    return out


def report(ssot: dict) -> str:
    cases = ssot["use_cases"]
    subtests = sum(len(p.get("subtests", [])) for p in ssot["pocs"])
    out = ["# Traceability R → UC → POC", "",
           "> สร้างโดย `scripts/validate_ssot.py` ห้ามแก้ด้วยมือ", "",
           f"Requirements {len(ssot['requirements'])} · Use cases {len(cases)} · "
           f"POC {len(ssot['pocs'])} · Subtests {subtests}", "",
           f"## ERROR ({len(errors(ssot))})", ""]
    out += [f"- {e}" for e in errors(ssot)] or ["- ไม่พบ"]
    out += ["", f"## GAP ({len(gaps(ssot))})", ""]
    out += [f"- {g}" for g in gaps(ssot)] or ["- ไม่พบ"]
    out += ["", "## ตาราง", "", "| Requirement | Use cases | POC | สถานะตรวจสอบ |", "|---|---|---|---|"]
    for req in ssot["requirements"]:
        linked = [c["id"] for c in cases if req["id"] in c["requirements"]]
        if "adr" in req:
            shown = "cross-cutting"
        elif len(linked) == len(cases):
            shown = f"ทั้งหมด ({len(linked)})"
        else:
            shown = ", ".join(linked) or "**ไม่มี**"
        out.append(f"| {req['id']} | {shown} | {', '.join(req['poc_ids'])} | {req['verification']} |")
    return "\n".join(out) + "\n"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ssot = load()
    if "--check" not in sys.argv[1:]:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(report(ssot), encoding="utf-8", newline="\n")
    for item in errors(ssot):
        print(f"ERROR {item}")
    for item in gaps(ssot):
        print(f"GAP   {item}")
    print(f"errors={len(errors(ssot))} gaps={len(gaps(ssot))}")
    return 1 if errors(ssot) else 0


if __name__ == "__main__":
    raise SystemExit(main())
