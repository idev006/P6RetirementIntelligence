"""Read the calculation rules and the expert's examples. A rule whose examples do not pass is handed on unapproved."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from p6ri.domain.benefits import Rule, oracle_problems

RULES_FILE = Path("config") / "benefit_rules.json"
ORACLE_FILE = Path("config") / "benefit_oracle.json"


def load_rules(root: Path) -> dict[str, Rule]:
    rules_path, oracle_path = root / RULES_FILE, root / ORACLE_FILE
    if not rules_path.is_file():
        return {}
    examples = json.loads(oracle_path.read_text(encoding="utf-8"))["examples"] if oracle_path.is_file() else []
    rules = {}
    for item in json.loads(rules_path.read_text(encoding="utf-8"))["rules"]:
        rule = Rule(**item)
        if oracle_problems(rule, examples):
            rule = replace(rule, approved_by="", approved_on="")
        rules[rule.code] = rule
    return rules
