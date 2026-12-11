"""Style variants: keys, artifact names and the small encoding helpers.

A project renders the same approved story once per selected visual style. This
module keeps the naming rules in one place so the graph, the UI, the CLI and
the store agree on which style a file belongs to.

Encoded selections travel through the UI and the graph as strings:

    ``<style-key>::panel-003``            a panel at the artwork checkpoint
    ``<style-key>::character::char-001``  a character reference
    ``<style-key>::background::loc-001``  a background plate
"""

from __future__ import annotations

import re
from pathlib import Path

from .schemas import StyleSource

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_ASSET_SEP = "::"


def style_key(value: str, *, fallback: str = "style") -> str:
    """Turn a filename or title into a safe, stable style key."""
    cleaned = _SLUG_RE.sub("-", (value or "").strip().lower()).strip("-")
    cleaned = cleaned[:60].strip("-")
    return cleaned or fallback


def style_name(path: Path) -> str:
    """A readable label for a style guide file."""
    stem = path.stem.replace("-", " ").replace("_", " ").strip()
    return stem.title() or path.name


def unique_keys(sources: list[StyleSource]) -> list[StyleSource]:
    """Disambiguate two guides whose filenames produce the same key."""
    seen: dict[str, int] = {}
    result: list[StyleSource] = []
    for source in sources:
        base = source.key
        count = seen.get(base, 0)
        seen[base] = count + 1
        key = base if count == 0 else f"{base}-{count + 1}"
        result.append(source.model_copy(update={"key": key}))
    return result


def artifact_name(base: str, key: str) -> str:
    """Per-style artifact name, e.g. ``visual_bible__classic-fantasy-dnd``."""
    return f"{base}__{key}"


def encode_asset(style: str, kind: str, target: str) -> str:
    return f"{style}{_ASSET_SEP}{kind}{_ASSET_SEP}{target}"


def parse_asset(value: str) -> tuple[str, str, str] | None:
    parts = (value or "").split(_ASSET_SEP)
    if len(parts) != 3 or parts[1] not in {"character", "background"}:
        return None
    style, kind, target = parts
    if not style or not target:
        return None
    return style, kind, target


def encode_panel(style: str, panel_id: str) -> str:
    return f"{style}{_ASSET_SEP}{panel_id}"


def parse_panel(value: str) -> tuple[str | None, str]:
    """Return ``(style, panel)``; a bare id means "every style"."""
    style, sep, panel = (value or "").partition(_ASSET_SEP)
    if sep and panel:
        return style, panel
    return None, value
