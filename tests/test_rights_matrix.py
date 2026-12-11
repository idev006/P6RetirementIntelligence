"""The one-screen table on the web must say what the bot's rules say."""

import json
import re

from p6ri.composition import PROJECT_ROOT
from p6ri.domain.eligibility import Case, decide

SCRIPT = (PROJECT_ROOT / "web" / "calc" / "src" / "data" / "rightsMatrix.js").read_text(encoding="utf-8")
VALUES = json.loads((PROJECT_ROOT / "config" / "eligibility_rules.json").read_text(encoding="utf-8"))["values"]
CASES = {"retire": (60, "retire"), "resign50": (55, "resign"), "resign": (45, "resign"),
         "disability": (None, "disability"), "abolished": (None, "abolished"), "dismissed": (None, "dismissed")}


def test_every_cell_matches_the_rules():
    rows = {name: re.findall(r"'(\w+)'", cells)
            for name, cells in re.findall(r"id: '(\w+)'.*?cells: \[([^\]]*)\]", SCRIPT)}
    assert set(rows) == {*CASES, "death"}
    for name, (age, reason) in CASES.items():
        for column, years in enumerate((0, 5, 15, 30)):
            wanted = {"pension": "pen", "gratuity": "gra", "none": "no"}[decide(Case(age, years, reason), VALUES).outcome]
            assert rows[name][column] == wanted, (name, years)
