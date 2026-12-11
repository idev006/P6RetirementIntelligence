"""Ways of asking for the members' pension formula, so the search finds it (drafts, search only).

  gpf_formula_phrasings.py [KNOWLEDGE.db]
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402

PHRASINGS = ("เป็น กบข. บำนาญเดือนละเท่าไหร่", "สมาชิก กบข. คำนวณบำนาญยังไง",
             "เป็นกบขคิดบำนาญยังไง", "เงินเดือนเท่านี้ อายุราชการเท่านี้ เป็น กบข. ได้บำนาญเดือนละเท่าไร",
             "วิธีคำนวณบำนาญของสมาชิก กบข. ทำอย่างไร")

path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "knowledge" / "knowledge.db"
print("added", KnowledgeBase(path).add_drafted_phrasings([("GPF-CALC-PENSION", text) for text in PHRASINGS]))
