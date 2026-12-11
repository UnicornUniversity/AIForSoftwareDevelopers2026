"""Font selection with Unicode support.

Windows ships Arial (Latin, Cyrillic, Greek) and Microsoft YaHei / Malgun
Gothic (CJK). The renderer picks a family from the output language, then falls
back through a list until one loads. If nothing loads, Pillow's built-in bitmap
font keeps the page readable but small.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

_FONT_DIRS = [
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/System/Library/Fonts"),
]

_CJK_LANGS = ("zh", "ja", "ko")
_CYRILLIC_LANGS = ("ru", "uk", "bg", "sr", "mk", "be")


def _families(language: str, bold: bool) -> list[str]:
    lang = (language or "en").lower()
    if lang.startswith(_CJK_LANGS):
        if bold:
            return ["msyhbd.ttc", "malgunbd.ttf", "YuGothB.ttc", "NotoSansCJK-Bold.ttc"]
        return ["msyh.ttc", "malgun.ttf", "YuGothM.ttc", "NotoSansCJK-Regular.ttc"]
    if lang.startswith(_CYRILLIC_LANGS):
        if bold:
            return ["arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
        return ["arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
    if bold:
        return [
            "arialbd.ttf",
            "segoeuib.ttf",
            "calibrib.ttf",
            "DejaVuSans-Bold.ttf",
            "LiberationSans-Bold.ttf",
        ]
    return [
        "arial.ttf",
        "segoeui.ttf",
        "calibri.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ]


def _find(name: str) -> Path | None:
    for folder in _FONT_DIRS:
        candidate = folder / name
        if candidate.is_file():
            return candidate
    return None


@lru_cache(maxsize=128)
def load_font(
    size: int, *, language: str = "en", bold: bool = False
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = max(7, int(size))
    for name in _families(language, bold):
        path = _find(name)
        if path is None:
            continue
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10
        return ImageFont.load_default()
