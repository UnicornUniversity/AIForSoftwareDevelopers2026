"""Fit one generated image into its panel rectangle."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

BLACK = (16, 16, 16)


def _placeholder(size: tuple[int, int], label: str, language: str) -> Image.Image:
    from .fonts import load_font

    digest = hashlib.sha256(label.encode("utf-8")).digest()
    base = (110 + digest[0] % 90, 110 + digest[1] % 90, 110 + digest[2] % 90)
    image = Image.new("RGB", size, base)
    draw = ImageDraw.Draw(image)
    font = load_font(max(10, min(size) // 14), language=language)
    draw.text(
        (size[0] // 2, size[1] // 2),
        f"{label}\n(image missing)",
        font=font,
        fill=(255, 255, 255),
        anchor="mm",
        align="center",
    )
    return image


def fit_panel(
    image_path: str | Path | None,
    size: tuple[int, int],
    *,
    label: str = "panel",
    language: str = "en",
) -> Image.Image:
    """Center-crop the artwork to exactly `size`; never letterbox a comic panel."""
    width, height = max(1, size[0]), max(1, size[1])
    if image_path is None:
        return _placeholder((width, height), label, language)
    path = Path(image_path)
    if not path.exists():
        return _placeholder((width, height), label, language)
    try:
        with Image.open(path) as image:
            image = image.convert("RGB")
            return ImageOps.fit(
                image, (width, height), method=Image.LANCZOS, centering=(0.5, 0.5)
            )
    except Exception:
        return _placeholder((width, height), label, language)


def draw_border(image: Image.Image, width: int = 3) -> None:
    draw = ImageDraw.Draw(image)
    inset = max(1, width // 2)
    draw.rectangle(
        (inset, inset, image.width - 1 - inset, image.height - 1 - inset),
        outline=BLACK,
        width=max(1, width),
    )
