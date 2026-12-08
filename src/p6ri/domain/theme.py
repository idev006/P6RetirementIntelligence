"""Appearance of a UI. A theme can never change what is said, only how it looks."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace

SYSTEM_ADMIN = "system_admin"
EDITABLE = ("title", "primary")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MIN_CONTRAST = 4.5  # white text on the primary colour (WCAG AA), for older readers


@dataclass(frozen=True)
class Theme:
    name: str
    layout: str  # "text": plain messages; "card": coloured card with buttons
    title: str
    primary: str
    text_size: str  # LINE Flex size keyword

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


PRESETS = {t.name: t for t in (
    Theme("plain", "text", "สวัสดิการผู้เกษียณ", "#1F3A5F", "md"),
    Theme("navy", "card", "สวัสดิการผู้เกษียณ", "#1F3A5F", "md"),
    Theme("maroon", "card", "สวัสดิการผู้เกษียณ", "#7A1F2B", "md"),
    Theme("large", "card", "สวัสดิการผู้เกษียณ", "#0B3D2E", "xl"),
)}
DEFAULT = PRESETS["plain"]


def contrast_with_white(color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(int(color[i:i + 2], 16)) for i in (1, 3, 5))
    return 1.05 / (0.2126 * red + 0.7152 * green + 0.0722 * blue + 0.05)


def customise(preset: str, changes: dict[str, str]) -> Theme:
    """Build a theme from a preset; raise ValueError with a reason code."""
    theme = PRESETS.get(preset)
    if theme is None:
        raise ValueError("unknown_theme")
    if set(changes) - set(EDITABLE):
        raise ValueError("not_editable")
    theme = replace(theme, **changes)
    if not theme.title.strip() or len(theme.title) > 40:
        raise ValueError("bad_title")
    if not _COLOR.fullmatch(theme.primary):
        raise ValueError("bad_color")
    if contrast_with_white(theme.primary) < MIN_CONTRAST:
        raise ValueError("low_contrast")
    return theme
