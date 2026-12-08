"""The single place secrets and local settings come from: environment variables, then .env.

.env is ignored by Git. Values are never printed or logged.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path


def load_settings(root: Path, environ: Mapping[str, str] = os.environ) -> dict[str, str]:
    values: dict[str, str] = {}
    env_file = root / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.partition("=")
            value = value.strip().strip("\"'")
            if separator and value and not name.lstrip().startswith("#"):
                values[name.strip()] = value
    values.update({name: value for name, value in environ.items() if value})
    return values


def require(settings: Mapping[str, str], name: str) -> str:
    value = settings.get(name, "")
    if not value:
        raise RuntimeError(f"{name} is not configured: set it in .env (see .env.example)")
    return value
