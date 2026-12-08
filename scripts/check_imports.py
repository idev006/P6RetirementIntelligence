"""Enforce the layer dependency rules of ADR-017/018 on src/p6ri.

Static check only: dynamic imports (importlib, __import__) are not detected.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
PACKAGE = "p6ri"

# layer -> other layers it may import (a layer may always import itself)
ALLOWED: dict[str, set[str]] = {
    "domain": set(),
    "application": {"domain"},
    "intelligence": {"application", "domain"},
    "adapters": {"application", "domain"},
    "orchestration": {"application", "domain"},
    "gateway": {"orchestration", "application", "domain"},
    "presentation": {"gateway"},
    "infrastructure": {"adapters", "application", "domain"},
}
COMPOSITION_ROOT = "composition"  # the only module that may wire every layer
STDLIB_ONLY = {"domain", "application", "orchestration", "gateway", "presentation"}
IO_MODULES = {"socket", "sqlite3", "urllib", "http", "subprocess", "ftplib", "smtplib"}
NO_IO = {"domain", "application"}


def imported_modules(tree: ast.AST, package: list[str]) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(node.lineno, alias.name) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            base += node.module.split(".") if node.module else []
            # "from p6ri import adapters" names the layer in the alias, not the module.
            if base == [PACKAGE]:
                found += [(node.lineno, f"{PACKAGE}.{a.name}") for a in node.names]
            else:
                found.append((node.lineno, ".".join(base)))
    return found


def violations(src: Path = SRC) -> list[str]:
    out: list[str] = []
    for path in sorted((src / PACKAGE).rglob("*.py")):
        parts = list(path.relative_to(src).with_suffix("").parts)
        where = path.relative_to(src).as_posix()
        if len(parts) == 2 and parts[1] in {"__init__", COMPOSITION_ROOT}:
            continue
        layer = parts[1]
        if layer not in ALLOWED:
            out.append(f"{where}: not inside a known layer")
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        for line, module in imported_modules(tree, parts[:-1]):
            top, _, rest = module.partition(".")
            if top == PACKAGE:
                target = rest.split(".")[0]
                if target != layer and target not in ALLOWED[layer]:
                    out.append(f"{where}:{line}: {layer} must not import {target or PACKAGE}")
            elif layer in NO_IO and top in IO_MODULES:
                out.append(f"{where}:{line}: {layer} must not do I/O ({top})")
            elif layer in STDLIB_ONLY and top not in sys.stdlib_module_names:
                out.append(f"{where}:{line}: {layer} must not import third-party {top}")
    return out


def main() -> int:
    found = violations()
    print("\n".join(found) if found else "OK: import boundaries respected")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
