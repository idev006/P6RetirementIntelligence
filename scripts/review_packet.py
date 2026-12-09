"""Prepare what the FAQ reviewer (.claude/agents/faq-reviewer.md) reads.

  review_packet.py [OUTPUT_DIR] [--stage STAGE]   default data/review/current (ignored by Git);
                                                  --stage keeps only the FAQs at that stage, e.g. ai_draft

Writes packet.json (latest version of each FAQ) and documents/<id>.txt, and prints the
exact-text checks that need no model: is each quote and answer found in its document.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from build_poc_faq import clean_pages, find_pdftotext  # noqa: E402
from law_markdown import as_text  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from thai_pdf import repair  # noqa: E402


def squash(text: str) -> str:
    """Ignore what copying changes without changing a word: line wrapping, footnote marks, bullet
    signs of symbol fonts, and sara am written as two signs."""
    text = re.sub("\u0e4d([\u0e48-\u0e4b]?)\u0e32", "\\1\u0e33", text)
    return re.sub("\\[\\d+\\]|\\s+|\uf0b7|\uf0d8", "", text)


def passages(answer: str, sources: int) -> list[str]:
    """A single answer, or the passages under their source labels."""
    if sources < 2:
        return [answer]
    return [p for p in re.split(r"(?m)^\[[^\]\n]+\]\n", answer) if p.strip()]


def exact_text_problems(items: list[dict], texts: dict[str, str]) -> list[str]:
    problems = []
    for item in items:
        cited = [squash(texts.get(e["document_id"], "")) for e in item["evidence"]]
        if not cited:
            problems.append(f"{item['faq_id']}: no evidence")
        for evidence, text in zip(item["evidence"], cited):
            if squash(evidence["quote"]) not in text:
                problems.append(f"{item['faq_id']}: quote not found in {evidence['document_id'] or '?'}")
        # An expert may write in their own words; this only reports it, for a person to judge.
        # Each labelled passage must come from the document its label stands for.
        parts = passages(item["answer"], len(cited))
        found = (all(squash(p) in text for p, text in zip(parts, cited))
                 if len(parts) == len(cited) else any(squash(item["answer"]) in t for t in cited))
        if cited and not found:
            problems.append(f"{item['faq_id']}: answer is not verbatim from a cited document")
    return problems


def document_texts(folder: Path) -> dict[str, str]:
    texts = {}
    for pdf in sorted(folder.glob("*.pdf")):
        done = subprocess.run([find_pdftotext(), "-enc", "UTF-8", "-raw", str(pdf), "-"],
                              capture_output=True, check=True)
        texts[pdf.stem] = "\n".join(clean_pages(repair(done.stdout.decode("utf-8", "replace"))))
    for transcript in sorted(folder.glob("*-ai-knowledge.md")):
        name = transcript.stem.removesuffix("-ai-knowledge")
        texts[name] = as_text(transcript.read_text(encoding="utf-8"))
    for prepared in sorted(folder.glob("*.txt")):  # text made with a better reader than pdftotext
        texts[prepared.stem] = prepared.read_text(encoding="utf-8")
    return texts


def write_packet(out: Path, items: list[dict], texts: dict[str, str], titles: dict[str, str]) -> None:
    (out / "documents").mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (out / "documents" / f"{name}.txt").write_text(text, encoding="utf-8")
    listing = {name: {"title": titles.get(name, ""), "characters": len(text)}
               for name, text in texts.items()}
    (out / "packet.json").write_text(
        json.dumps({"documents": listing, "items": items}, ensure_ascii=False, indent=1),
        encoding="utf-8")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(argv[0]) if argv and not argv[0].startswith("--") else ROOT / "data" / "review" / "current"
    index = json.loads((ROOT / "data" / "documents" / "index.json").read_text(encoding="utf-8"))
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    items = base.review_items()
    if "--stage" in argv[:-1]:  # only the FAQs at this stage, e.g. ai_draft
        wanted = {r["faq_id"] for r in base.listing() if r["stage"] == argv[argv.index("--stage") + 1]}
        items = [i for i in items if i["faq_id"] in wanted]
    texts = document_texts(ROOT / "data" / "documents")
    write_packet(out, items, texts, {k: v["title"] for k, v in index.items()})
    print(f"packet: {len(items)} FAQ, {len(texts)} documents -> {out}")
    print(*exact_text_problems(items, texts) or ["exact-text checks: no problem"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
