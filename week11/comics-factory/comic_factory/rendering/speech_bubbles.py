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
    # How much of the bubble sits on a character or the panel's focal object.
    # The planner tries to make this zero; a positive value is reported so the
    # page can be re-lettered rather than silently covering a face.
    character_overlap_area: int = 0
    focus_overlap_area: int = 0

    @property
    def covers_character(self) -> bool:
        return self.character_overlap_area > 0

    @property
    def covers_focus(self) -> bool:
        return self.focus_overlap_area > 0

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


def _candidate_rects(
    anchors: list[str],
    area: tuple[int, int, int, int],
    width: int,
    height: int,
) -> list[tuple[tuple[int, int, int, int], str, float]]:
    """Anchor positions first, then a fine grid over the free area.

    A comic panel does not only have four usable corners. When the corners are
    occupied by a face or by the focal object, a free strip along an edge is
    usually the right place for a smaller bubble. Grid positions carry a
    distance penalty from the requested corner, so an anchor always wins when
    it is free.
    """
    x0, y0, x1, y1 = area
    result: list[tuple[tuple[int, int, int, int], str, float]] = []
    seen: set[tuple[int, int, int, int]] = set()

    def add(rect: tuple[int, int, int, int], label: str, rank: float) -> None:
        clamped = _clamp_rect(rect, area)
        if clamped in seen:
            return
        seen.add(clamped)
        result.append((clamped, label, rank))

    for rank, anchor in enumerate(anchors):
        add(_anchor_rect(anchor, area, width, height), anchor, float(rank))

    requested = _anchor_rect(anchors[0], area, width, height)
    req_cx = (requested[0] + requested[2]) / 2
    req_cy = (requested[1] + requested[3]) / 2
    span_x = max(0, x1 - x0 - width)
    span_y = max(0, y1 - y0 - height)
    steps = 12
    max_distance = math.hypot(x1 - x0, y1 - y0) or 1.0
    for ix in range(steps + 1):
        for iy in range(steps + 1):
            x = x0 + int(round(span_x * ix / steps))
            y = y0 + int(round(span_y * iy / steps))
            rect = (x, y, x + width, y + height)
            cx = (rect[0] + rect[2]) / 2
            cy = (rect[1] + rect[3]) / 2
            distance = math.hypot(cx - req_cx, cy - req_cy) / max_distance
            add(rect, "free", 10.0 + distance)
    return result


def _fit_text(
    kind: str,
    text: str,
    language: str,
    area: tuple[int, int, int, int],
    *,
    shrink: float = 1.0,
) -> tuple[int, list[str], int]:
    """Return (font_size, wrapped_lines, pad).

    Bubbles are deliberately modest: a smaller bubble leaves the face and the
    focal object visible. ``shrink`` lets the planner try an even smaller
    lettering block when the first size would cover a character.
    """
    area_w = area[2] - area[0]
    area_h = area[3] - area[1]
    base = int(min(area_w, area_h) * (0.062 if kind in ("speech", "thought") else 0.048))
    base = int(base * max(shrink, 0.5))
    base = max(9, min(base, 28))
    if kind == "sfx":
        base = int(base * 1.4)
    if kind == "thought":
        # An ellipse contains a rectangle only at 1/sqrt(2) of its axes, so the
        # text block is fitted to a smaller share and the bubble is inflated.
        width_share, height_share = 0.36, 0.34
    elif kind == "speech":
        width_share, height_share = 0.50, 0.42
    elif kind == "sfx":
        width_share, height_share = 0.78, 0.56
    else:
        width_share, height_share = 0.84, 0.58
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


def _direction_to(
    rect: tuple[int, int, int, int], point: tuple[int, int]
) -> str:
    """Nearest eight-way tail direction from a bubble centre to a point."""
    cx = (rect[0] + rect[2]) / 2
    cy = (rect[1] + rect[3]) / 2
    dx, dy = point[0] - cx, point[1] - cy
    if dx == 0 and dy == 0:
        return "down"
    return max(
        _TAIL_VECTORS,
        key=lambda name: dx * _TAIL_VECTORS[name][0] + dy * _TAIL_VECTORS[name][1],
    )


def _tail_for(
    plan_kind: str,
    rect: tuple[int, int, int, int],
    panel: tuple[int, int, int, int],
    direction: str | None,
    speaker_point: tuple[int, int] | None = None,
) -> tuple[list[tuple[tuple[int, int], tuple[int, int], tuple[int, int]]], list[tuple[int, int, int]]]:
    cx = (rect[0] + rect[2]) / 2
    cy = (rect[1] + rect[3]) / 2
    panel_cy = (panel[1] + panel[3]) / 2
    panel_cx = (panel[0] + panel[2]) / 2

    if speaker_point is not None:
        # Aim straight at the speaker rather than at an eight-way compass
        # point; on a two-shot the difference is the speaker vs. the neighbour.
        dx = speaker_point[0] - cx
        dy = speaker_point[1] - cy
        if dx == 0 and dy == 0:
            dx, dy = 0.0, 1.0
    elif not direction or direction == "none":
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
    span = min(panel[2] - panel[0], panel[3] - panel[1])
    tail_len = max(10, int(span * 0.07))
    if speaker_point is not None:
        # Reach partway to the speaker so the tail names the right person,
        # but never turn it into a beam across the whole panel.
        distance = math.hypot(speaker_point[0] - cx, speaker_point[1] - cy)
        tail_len = max(tail_len, min(int(distance * 0.5), int(span * 0.2)))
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
    speaker_points: dict[str, tuple[int, int]] | None = None,
    avoid_rects: list[tuple[int, int, int, int]] | None = None,
    focus_rects: list[tuple[int, int, int, int]] | None = None,
) -> list[BubblePlan]:
    """Lay out every line inside one panel without drawing anything.

    ``speaker_points`` (speaker id -> pixel point) aims each speech or thought
    tail at the place where that character stands. ``avoid_rects`` marks faces
    and bodies; ``focus_rects`` marks the panel's important object or focal
    action. A bubble moves to another anchor, then to a free strip and, if
    necessary, shrinks, so it covers neither. Bubble-to-bubble collisions still
    dominate, because overlapping words are worse than covering a drawing.
    """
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

    avoid = avoid_rects or []
    focus = focus_rects or []
    diagonal = math.hypot(area[2] - area[0], area[3] - area[1]) or 1.0
    for line in lines:
        requested = line.anchor if line.anchor in _ANCHORS else "top-left"
        candidates_order = [requested] + [
            anchor for anchor in _ANCHORS if anchor != requested
        ]
        speaker_point = (
            speaker_points.get(line.speaker_id)
            if speaker_points and line.speaker_id
            else None
        )

        # Try the requested size first. If every candidate spot would sit on a
        # character or on the focal object, shrink the lettering and look again.
        # Bubble-to-bubble collisions dominate: overlapping words are worse
        # than covering a drawing, so a free spot for the text always wins.
        # Among free spots, the one nearest the speaker wins: a bubble on the
        # far side of a two-shot sends its tail to the wrong character.
        chosen: tuple | None = None
        base_size: int | None = None
        for shrink in (1.0, 0.86, 0.74, 0.62, 0.52):
            size, wrapped, pad = _fit_text(
                line.kind, line.text, language, area, shrink=shrink
            )
            if base_size is None:
                base_size = size
            font = load_font(size, language=language, bold=line.kind == "sfx")
            text_w, text_h = _text_size(wrapped, font)
            need_w, need_h = text_w + 2 * pad, text_h + 2 * pad
            if line.kind == "thought":
                # Ellipse: inflate so an inscribed rectangle still holds text.
                need_w = int(need_w * 1.42)
                need_h = int(need_h * 1.42)
            width = min(area[2] - area[0], need_w)
            height = min(area[3] - area[1], need_h)

            best_for_size: tuple | None = None
            for rect, used, rank in _candidate_rects(
                candidates_order, area, width, height
            ):
                bubble_overlap = sum(_overlap(rect, other) for other in taken)
                character_overlap = sum(_overlap(rect, other) for other in avoid)
                focus_overlap = sum(_overlap(rect, other) for other in focus)
                distance = 0.0
                if speaker_point is not None:
                    distance = (
                        math.hypot(
                            (rect[0] + rect[2]) / 2 - speaker_point[0],
                            (rect[1] + rect[3]) / 2 - speaker_point[1],
                        )
                        / diagonal
                    )
                # A small size penalty keeps readable larger lettering when a
                # smaller bubble would only be marginally closer.
                size_penalty = (base_size - size) * 0.01
                score = (
                    1 if bubble_overlap else 0,
                    bubble_overlap,
                    character_overlap,
                    focus_overlap,
                    round(distance + size_penalty, 4),
                    rank,
                )
                if best_for_size is None or score < best_for_size[0]:
                    best_for_size = (
                        score,
                        rect,
                        used,
                        size,
                        wrapped,
                        pad,
                        character_overlap,
                        focus_overlap,
                    )
            assert best_for_size is not None
            if chosen is None or best_for_size[0] < chosen[0]:
                chosen = best_for_size
        assert chosen is not None
        _score, rect, used, size, wrapped, pad, character_overlap, focus_overlap = chosen
        font = load_font(size, language=language, bold=line.kind == "sfx")
        text_w, text_h = _text_size(wrapped, font)
        taken.append(rect)

        tail_points: list[tuple[int, int]] = []
        tail_circles: list[tuple[int, int, int]] = []
        if line.kind in ("speech", "thought"):
            direction = line.tail
            if speaker_point is not None:
                direction = _direction_to(rect, speaker_point)
            raw, circles = _tail_for(
                line.kind, rect, panel_box, direction, speaker_point=speaker_point
            )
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
                crowded=sum(_overlap(rect, other) for other in taken[:-1]) > 0,
                character_overlap_area=character_overlap,
                focus_overlap_area=focus_overlap,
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
