"""Deterministic lettering: wrap text, size a bubble, place it, draw it.

The image model never draws words. This module measures real font metrics, so
a bubble is exactly as large as its text, and it moves a bubble rather than
letting it collide with another one or leave the panel.

`plan_bubbles` is pure geometry and is unit-tested without rendering. Drawing
uses the same plans, so what the tests check is what the page shows.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PIL import ImageDraw

from ..schemas import Dialogue
from .fonts import load_font

BLACK = (16, 16, 16)
WHITE = (255, 255, 255)
CAPTION_FILL = (255, 246, 214)

# Candidate anchors in priority order after the requested one. Centre is
# deliberately absent: a bubble in the middle covers the subject.
_ANCHORS = [
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
    "top",
    "bottom",
    "left",
    "right",
]

_TAIL_VECTORS = {
    "down-left": (-0.7, 1.0),
    "down": (0.0, 1.0),
    "down-right": (0.7, 1.0),
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
    "up-left": (-0.7, -1.0),
    "up": (0.0, -1.0),
    "up-right": (0.7, -1.0),
}


@dataclass
class BubblePlan:
    line_id: str
    kind: str
    speaker_id: str | None
    anchor: str
    anchor_used: str
    rect: tuple[int, int, int, int]
    font_size: int
    wrapped: list[str]
    tail: list[tuple[int, int]] = field(default_factory=list)
    tail_circles: list[tuple[int, int, int]] = field(default_factory=list)
    overflow: bool = False
    crowded: bool = False

    @property
    def width(self) -> int:
        return self.rect[2] - self.rect[0]

    @property
    def height(self) -> int:
        return self.rect[3] - self.rect[1]


def _wrap(text: str, font, max_width: float) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        if font.getlength(word) > max_width and not current:
            # Break a single over-long word by character.
            chunk = ""
            for char in word:
                if font.getlength(chunk + char) <= max_width or not chunk:
                    chunk += char
                else:
                    lines.append(chunk)
                    chunk = char
            current = chunk
            continue
        trial = f"{current} {word}".strip() if current else word
        if font.getlength(trial) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _text_size(lines: list[str], font, spacing: int = 2) -> tuple[int, int]:
    if not lines:
        return 0, 0
    width = max(int(math.ceil(font.getlength(line))) for line in lines)
    ascent, descent = font.getmetrics()
    height = (ascent + descent) * len(lines) + spacing * (len(lines) - 1)
    return width, int(height)


def _anchor_rect(
    anchor: str, area: tuple[int, int, int, int], width: int, height: int
) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = area
    if "left" in anchor:
        x = x0
    elif "right" in anchor:
        x = x1 - width
    else:
        x = x0 + (x1 - x0 - width) // 2
    if "top" in anchor:
        y = y0
    elif "bottom" in anchor:
        y = y1 - height
    else:
        y = y0 + (y1 - y0 - height) // 2
    if anchor == "top":
        y = y0
    elif anchor == "bottom":
        y = y1 - height
    return (x, y, x + width, y + height)


def _clamp_rect(
    rect: tuple[int, int, int, int], area: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = rect
    area_x0, area_y0, area_x1, area_y1 = area
    width = min(x1 - x0, area_x1 - area_x0)
    height = min(y1 - y0, area_y1 - area_y0)
    x = min(max(x0, area_x0), area_x1 - width)
    y = min(max(y0, area_y0), area_y1 - height)
    return (x, y, x + width, y + height)


def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> int:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0


def _fit_text(
    kind: str,
    text: str,
    language: str,
    area: tuple[int, int, int, int],
) -> tuple[int, list[str], int]:
    """Return (font_size, wrapped_lines, pad)."""
    area_w = area[2] - area[0]
    area_h = area[3] - area[1]
    base = int(min(area_w, area_h) * (0.085 if kind in ("speech", "thought") else 0.065))
    base = max(11, min(base, 34))
    if kind == "sfx":
        base = int(base * 1.5)
    if kind == "thought":
        # An ellipse contains a rectangle only at 1/sqrt(2) of its axes, so the
        # text block is fitted to a smaller share and the bubble is inflated.
        width_share, height_share = 0.44, 0.42
    elif kind == "speech":
        width_share, height_share = 0.62, 0.55
    else:
        width_share, height_share = 0.92, 0.72
    max_width = max(40, int(area_w * width_share))
    max_height = max(30, int(area_h * height_share))

    smallest: tuple[int, list[str], int] | None = None
    for size in range(base, 7, -1):
        font = load_font(size, language=language, bold=kind == "sfx")
        pad = max(6, int(size * 0.8))
        wrapped = _wrap(text, font, max_width - 2 * pad)
        text_w, text_h = _text_size(wrapped, font)
        if text_w + 2 * pad <= max_width and text_h + 2 * pad <= max_height:
            return size, wrapped, pad
        smallest = (size, wrapped, pad)
    if smallest is None:
        font = load_font(8, language=language, bold=kind == "sfx")
        pad = 6
        return 8, _wrap(text, font, max_width - 2 * pad), pad
    return smallest


def _tail_for(
    plan_kind: str,
    rect: tuple[int, int, int, int],
    panel: tuple[int, int, int, int],
    direction: str | None,
) -> tuple[list[tuple[tuple[int, int], tuple[int, int], tuple[int, int]]], list[tuple[int, int, int]]]:
    cx = (rect[0] + rect[2]) / 2
    cy = (rect[1] + rect[3]) / 2
    panel_cy = (panel[1] + panel[3]) / 2
    panel_cx = (panel[0] + panel[2]) / 2

    if not direction or direction == "none":
        if cy < panel_cy:
            dx, dy = 0.0, 1.0
        else:
            dx, dy = 0.0, -1.0
        if abs(cx - panel_cx) > (panel[2] - panel[0]) * 0.18:
            dx = 0.6 if cx < panel_cx else -0.6
            dy = 1.0 if cy < panel_cy else -1.0
    else:
        dx, dy = _TAIL_VECTORS.get(direction, (0.0, 1.0))
    magnitude = math.hypot(dx, dy) or 1.0
    dx, dy = dx / magnitude, dy / magnitude

    half_w = (rect[2] - rect[0]) / 2
    half_h = (rect[3] - rect[1]) / 2
    scale = min(
        half_w / abs(dx) if dx else float("inf"),
        half_h / abs(dy) if dy else float("inf"),
    )
    edge_x = cx + dx * scale
    edge_y = cy + dy * scale
    tail_len = max(10, int(min(panel[2] - panel[0], panel[3] - panel[1]) * 0.07))
    tip_x = min(max(edge_x + dx * tail_len, panel[0] + 1), panel[2] - 1)
    tip_y = min(max(edge_y + dy * tail_len, panel[1] + 1), panel[3] - 1)

    perp_x, perp_y = -dy, dx
    base_half = max(5.0, min(half_w, half_h) * 0.18)
    base_a = (int(edge_x + perp_x * base_half), int(edge_y + perp_y * base_half))
    base_b = (int(edge_x - perp_x * base_half), int(edge_y - perp_y * base_half))

    if plan_kind == "thought":
        circles = []
        for step, factor in ((1.35, 0.22), (2.05, 0.15), (2.65, 0.09)):
            radius = max(3, int(min(half_w, half_h) * factor))
            px = int(edge_x + dx * tail_len * step)
            py = int(edge_y + dy * tail_len * step)
            circles.append(
                (
                    min(max(px, panel[0] + radius), panel[2] - radius),
                    min(max(py, panel[1] + radius), panel[3] - radius),
                    radius,
                )
            )
        return [], circles

    return [(base_a, base_b, (int(tip_x), int(tip_y)))], []


def plan_bubbles(
    panel_box: tuple[int, int, int, int],
    lines: list[Dialogue],
    *,
    language: str = "en",
) -> list[BubblePlan]:
    """Lay out every line inside one panel without drawing anything."""
    if not lines:
        return []
    inset = max(4, int(min(panel_box[2] - panel_box[0], panel_box[3] - panel_box[1]) * 0.03))
    area = (
        panel_box[0] + inset,
        panel_box[1] + inset,
        panel_box[2] - inset,
        panel_box[3] - inset,
    )
    plans: list[BubblePlan] = []
    taken: list[tuple[int, int, int, int]] = []

    for line in lines:
        size, wrapped, pad = _fit_text(line.kind, line.text, language, area)
        font = load_font(size, language=language, bold=line.kind == "sfx")
        text_w, text_h = _text_size(wrapped, font)
        need_w, need_h = text_w + 2 * pad, text_h + 2 * pad
        if line.kind == "thought":
            # Ellipse: inflate so an inscribed rectangle still holds the text.
            need_w = int(need_w * 1.42)
            need_h = int(need_h * 1.42)
        width = min(area[2] - area[0], need_w)
        height = min(area[3] - area[1], need_h)

        requested = line.anchor if line.anchor in _ANCHORS else "top-left"
        candidates = [requested] + [anchor for anchor in _ANCHORS if anchor != requested]
        best: tuple[int, tuple[int, int, int, int], str] | None = None
        for anchor in candidates:
            rect = _clamp_rect(_anchor_rect(anchor, area, width, height), area)
            overlap = sum(_overlap(rect, other) for other in taken)
            if best is None or overlap < best[0]:
                best = (overlap, rect, anchor)
            if overlap == 0:
                break
        overlap, rect, used = best  # type: ignore[misc]
        taken.append(rect)

        tail_points: list[tuple[int, int]] = []
        tail_circles: list[tuple[int, int, int]] = []
        if line.kind in ("speech", "thought"):
            raw, circles = _tail_for(line.kind, rect, panel_box, line.tail)
            tail_points = [raw[0][0], raw[0][1], raw[0][2]] if raw else []
            tail_circles = circles

        if line.kind == "thought":
            available_w = (rect[2] - rect[0]) / 1.42
            available_h = (rect[3] - rect[1]) / 1.42
        else:
            available_w = rect[2] - rect[0]
            available_h = rect[3] - rect[1]
        overflow = (text_w + 2 * pad) > available_w + 1 or (
            text_h + 2 * pad
        ) > available_h + 1

        plans.append(
            BubblePlan(
                line_id=line.id,
                kind=line.kind,
                speaker_id=line.speaker_id,
                anchor=line.anchor,
                anchor_used=used,
                rect=rect,
                font_size=size,
                wrapped=wrapped,
                tail=tail_points,
                tail_circles=tail_circles,
                overflow=overflow,
                crowded=overlap > 0,
            )
        )
    return plans


def draw_bubbles(
    draw: ImageDraw.ImageDraw, plans: list[BubblePlan], *, language: str = "en"
) -> None:
    for plan in plans:
        size = plan.font_size
        font = load_font(size, language=language, bold=plan.kind == "sfx")
        x0, y0, x1, y1 = plan.rect
        width = max(2, size // 7)
        text = "\n".join(plan.wrapped)
        center = ((x0 + x1) // 2, (y0 + y1) // 2)

        if plan.kind == "sfx":
            stroke = max(3, size // 4)
            draw.multiline_text(
                center,
                text,
                font=font,
                fill=BLACK,
                anchor="mm",
                align="center",
                spacing=2,
                stroke_width=stroke,
                stroke_fill=WHITE,
            )
            continue

        if plan.kind == "thought":
            for cx, cy, radius in plan.tail_circles:
                draw.ellipse(
                    (cx - radius, cy - radius, cx + radius, cy + radius),
                    fill=WHITE,
                    outline=BLACK,
                    width=max(2, width // 2),
                )
            draw.ellipse(plan.rect, fill=WHITE, outline=BLACK, width=width)
        elif plan.kind in ("narration", "caption"):
            draw.rectangle(plan.rect, fill=CAPTION_FILL, outline=BLACK, width=width)
        else:
            if plan.tail:
                draw.polygon(plan.tail, fill=WHITE, outline=BLACK)
            # Keep the corner radius inside the text padding.
            pad = max(6, int(size * 0.8))
            radius = min(int(min(plan.width, plan.height) * 0.3), pad)
            draw.rounded_rectangle(
                plan.rect, radius=radius, fill=WHITE, outline=BLACK, width=width
            )

        draw.multiline_text(
            center,
            text,
            font=font,
            fill=BLACK,
            anchor="mm",
            align="center",
            spacing=2,
        )
