"""Pre-artwork storyboard mockups drawn with Pillow.

The storyboard checkpoint used to show only empty panel rectangles. This module
turns the approved layout, the Visual Director's character positions and the
script into a readable sketch: characters appear as labelled shapes, and every
line of dialogue is a real bubble with a tail aimed at its speaker. It runs
before any OpenAI image call, so a user can see who stands where and who says
what while a change is still cheap.

The page reuses the finished page's geometry and the same bubble planner, so
the mockup predicts the final composition instead of inventing a second one.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import Iterable

from PIL import Image, ImageColor, ImageDraw

from ..schemas import (
    ComicScript,
    Dialogue,
    PageLayout,
    Panel,
    PanelImageSpecification,
    Storyboard,
    VisualBible,
)
from .fonts import load_font
from .page_composer import character_avoid_rects, panel_boxes, page_pixels
from .speech_bubbles import draw_bubbles, plan_bubbles

PAPER = (253, 252, 248)
PANEL_FILL = (246, 245, 238)
INK = (24, 24, 24)
MUTED = (92, 92, 92)
TAG_FILL = (255, 255, 255)

# Pastel fills used when the style palette is absent or too dark to read.
_FALLBACK_TINTS = [
    (205, 225, 245),
    (245, 215, 205),
    (215, 240, 215),
    (240, 230, 190),
    (225, 215, 245),
    (245, 220, 235),
    (215, 240, 240),
    (235, 225, 205),
]


@dataclass(frozen=True)
class CharacterMark:
    """Where one character stands inside a panel, in normalized coordinates."""

    character_id: str
    name: str
    x: float
    y: float
    scale: float
    note: str = ""


@dataclass
class RenderedSketchPage:
    image: Image.Image
    boxes: dict[str, tuple[int, int, int, int]]
    width: int
    height: int


def _palette(values: Iterable[str]) -> list[tuple[int, int, int]]:
    colours: list[tuple[int, int, int]] = []
    for value in values or ():
        try:
            rgb = ImageColor.getrgb(str(value))
        except (ValueError, AttributeError):
            continue
        if len(rgb) == 3:
            colours.append(rgb)
    return colours


def _muted(rgb: tuple[int, int, int], strength: float = 0.32) -> tuple[int, int, int]:
    """Blend a palette colour toward white so black text stays readable."""
    return tuple(
        int(round(255 - (255 - channel) * strength)) for channel in rgb
    )


def _outline(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    return tuple(max(0, int(channel * 0.55)) for channel in rgb)


def _character_colours(
    character_id: str, index: int, palette: list[tuple[int, int, int]]
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    if palette:
        base = palette[index % len(palette)]
        return _muted(base), _outline(base)
    digest = hashlib.sha256(character_id.encode("utf-8")).digest()
    fill = _FALLBACK_TINTS[digest[0] % len(_FALLBACK_TINTS)]
    outline = tuple(max(0, channel - 90) for channel in fill)
    return fill, outline


def _parse_position(
    text: str, index: int, count: int, camera_distance: str = ""
) -> tuple[float, float, float]:
    """Read a Visual Director position sentence into (x, y, size) hints.

    The director writes prose ("kneeling left-centre", "small silhouetted
    figure ... right of centre background"), not coordinates. These cues are
    intentionally forgiving: an unparsed position falls back to an even spread
    across the panel, which still reads better than a single overlapping blob.

    ``camera_distance`` supplies the vertical framing: in a close-up the face
    sits high in the panel even when the prose only says "centre-left", and a
    bubble placed for a waist-up shot would otherwise land on it.
    """
    lowered = (text or "").lower()
    camera = (camera_distance or "").lower()
    x: float | None = None

    if any(token in lowered for token in ("far left", "left edge", "frame left")):
        x = 0.14
    elif any(token in lowered for token in ("centre-left", "center-left")):
        x = 0.28
    elif any(token in lowered for token in ("centre-right", "center-right")):
        x = 0.72
    elif any(token in lowered for token in ("far right", "right edge", "frame right")):
        x = 0.86
    else:
        # Use the first positional cue: "enter from the right ... lower left"
        # describes the hands at the right, not a later landmark on the left.
        positions = {
            token: lowered.find(token)
            for token in ("left", "right", "centre", "center", "middle")
            if token in lowered
        }
        if positions:
            token = min(positions, key=positions.get)
            x = 0.28 if token == "left" else 0.72 if token == "right" else 0.5
    if x is None:
        x = (index + 1) / (count + 1) if count else 0.5

    # Framing first: a close-up puts the face in the upper half of the panel
    # and fills much of it, so the head/body no-lettering zone must be large.
    # A wide shot leaves a small figure lower down. Explicit words in the
    # position sentence override this base.
    if "close" in camera:
        y, scale = 0.42, 1.55
    elif "wide" in camera:
        y, scale = 0.62, 0.7
    elif "medium" in camera:
        y, scale = 0.56, 1.0
    else:
        y, scale = 0.62, 0.8
    if any(token in lowered for token in ("foreground", "close-up", "close up")):
        y, scale = 0.78, max(scale, 1.0)
    if any(token in lowered for token in ("background", "distance", "silhouette")):
        y, scale = 0.34, 0.52
    if "middle distance" in lowered or "mid-distance" in lowered:
        y, scale = 0.5, 0.65
    if any(token in lowered for token in ("upper", "top of frame")):
        y = min(y, 0.3)
    if any(token in lowered for token in ("lower", "bottom", "ground", "kneel")):
        y = max(y, 0.8)
    if ("only" in lowered and "hand" in lowered) or "hands enter" in lowered:
        scale = 0.62
    if "silhouette" in lowered:
        scale = min(scale, 0.5)

    return (
        min(max(x, 0.1), 0.9),
        min(max(y, 0.18), 0.9),
        min(max(scale, 0.45), 1.7),
    )


def character_marks(
    panel: Panel | None,
    specification: PanelImageSpecification | None,
    bible: VisualBible,
) -> list[CharacterMark]:
    """Place the panel's cast from the Visual Director's position sentences."""
    if panel is None:
        return []
    ids = list(panel.character_ids)
    if specification is not None:
        for character_id in specification.character_positions:
            if character_id not in ids:
                ids.append(character_id)
    if not ids:
        return []

    marks: list[CharacterMark] = []
    for index, character_id in enumerate(ids):
        name = character_id
        try:
            name = bible.character(character_id).name
        except KeyError:
            pass
        note = (
            specification.character_positions.get(character_id, "")
            if specification is not None
            else ""
        )
        camera = specification.camera_distance if specification is not None else ""
        x, y, scale = _parse_position(
            note, index, len(ids), camera_distance=camera
        )
        marks.append(CharacterMark(character_id, name, x, y, scale, note))

    # Two characters can parse to the same cue ("at the table"). Nudge the
    # later one aside so both labels remain legible.
    for index, mark in enumerate(marks):
        for earlier in marks[:index]:
            if abs(mark.x - earlier.x) < 0.16 and abs(mark.y - earlier.y) < 0.18:
                shifted = mark.x + (0.16 if mark.x <= earlier.x else -0.16)
                marks[index] = replace(
                    mark, x=min(max(shifted, 0.1), 0.9)
                )
                mark = marks[index]
    return marks


def _overlaps(
    first: tuple[int, int, int, int], second: tuple[int, int, int, int]
) -> bool:
    return (
        min(first[2], second[2]) - max(first[0], second[0]) > 0
        and min(first[3], second[3]) - max(first[1], second[1]) > 0
    )


def _free_rect(
    candidates: list[tuple[int, int]],
    size: tuple[int, int],
    width: int,
    height: int,
    avoid: list[tuple[int, int, int, int]],
) -> tuple[int, int, int, int] | None:
    tag_w, tag_h = size
    for x, y in candidates:
        x = min(max(x, 4), max(4, width - tag_w - 4))
        y = min(max(y, 4), max(4, height - tag_h - 4))
        rect = (x, y, x + tag_w, y + tag_h)
        if not any(_overlaps(rect, other) for other in avoid):
            return rect
    return None


def _draw_panel_tag(
    draw: ImageDraw.ImageDraw,
    panel: Panel | None,
    width: int,
    height: int,
    language: str,
    avoid: list[tuple[int, int, int, int]] | None = None,
) -> tuple[int, int, int, int] | None:
    label = panel.id if panel is not None else "panel"
    if panel is not None:
        label = f"{panel.id} · {panel.beat}"
    font = load_font(max(8, min(width, height) // 30), language=language, bold=True)
    box = draw.textbbox((0, 0), label, font=font)
    text_w, text_h = box[2] - box[0], box[3] - box[1]
    pad = 4
    tag_w, tag_h = text_w + 2 * pad, text_h + 2 * pad
    rect = _free_rect(
        [
            (6, 6),
            (width - tag_w - 6, 6),
            (width - tag_w - 6, height - tag_h - 6),
            (6, height - tag_h - 6),
        ],
        (tag_w, tag_h),
        width,
        height,
        avoid or [],
    )
    if rect is None:
        return None
    draw.rounded_rectangle(
        rect, radius=4, fill=TAG_FILL, outline=INK, width=1
    )
    draw.text(
        (rect[0] + pad - box[0], rect[1] + pad - box[1]),
        label,
        font=font,
        fill=INK,
    )
    return rect


def _draw_character(
    draw: ImageDraw.ImageDraw,
    mark: CharacterMark,
    width: int,
    height: int,
    colours: tuple[tuple[int, int, int], tuple[int, int, int]],
    language: str,
    avoid: list[tuple[int, int, int, int]] | None = None,
) -> tuple[int, int, int, int] | None:
    fill, outline = colours
    cx = int(mark.x * width)
    cy = int(mark.y * height)
    figure_h = int(height * 0.34 * mark.scale)
    figure_h = max(30, min(figure_h, int(height * 0.62)))
    body_w = max(16, int(figure_h * 0.42))
    head_r = max(7, int(figure_h * 0.15))
    line_width = max(2, min(width, height) // 220)

    body_top = cy - int(figure_h * 0.18)
    body_bottom = cy + int(figure_h * 0.42)
    head_cy = body_top - head_r

    draw.rounded_rectangle(
        (cx - body_w // 2, body_top, cx + body_w // 2, body_bottom),
        radius=max(4, body_w // 3),
        fill=fill,
        outline=outline,
        width=line_width,
    )
    draw.ellipse(
        (cx - head_r, head_cy - head_r, cx + head_r, head_cy + head_r),
        fill=fill,
        outline=outline,
        width=line_width,
    )

    label = mark.name
    if "hands" in mark.note.lower():
        label = f"{label} (hands)"
    font_size = max(9, min(18, min(width, height) // 26))
    font = load_font(font_size, language=language, bold=True)
    max_label_width = max(30, int(width * 0.55))
    while font_size > 8 and font.getlength(label) > max_label_width:
        font_size -= 1
        font = load_font(font_size, language=language, bold=True)

    box = draw.textbbox((0, 0), label, font=font)
    text_w, text_h = box[2] - box[0], box[3] - box[1]
    pad_x, pad_y = 4, 2
    tag_w, tag_h = text_w + 2 * pad_x, text_h + 2 * pad_y
    candidates = [
        (cx - tag_w // 2, body_bottom + 4),
        (cx - tag_w // 2, head_cy - head_r - tag_h - 4),
        (cx + body_w // 2 + 6, cy - tag_h // 2),
        (cx - body_w // 2 - tag_w - 6, cy - tag_h // 2),
    ]
    rect = _free_rect(
        candidates, (tag_w, tag_h), width, height, avoid or []
    )
    if rect is None:
        # Labels carry the character's identity; keep one even if crowded.
        rect = _free_rect(
            [(cx - tag_w // 2, body_bottom + 4)],
            (tag_w, tag_h),
            width,
            height,
            [],
        )
    if rect is None:
        return None
    draw.rounded_rectangle(
        rect, radius=3, fill=TAG_FILL, outline=outline, width=1
    )
    draw.text(
        (rect[0] + pad_x - box[0], rect[1] + pad_y - box[1]),
        label,
        font=font,
        fill=INK,
    )
    return rect


def _adapt_lines(
    lines: list[Dialogue], marks: list[CharacterMark]
) -> list[Dialogue]:
    """Keep each bubble on the speaker's side; the tail points at the mark."""
    by_id = {mark.character_id: mark for mark in marks}
    adapted: list[Dialogue] = []
    for line in lines:
        mark = by_id.get(line.speaker_id) if line.speaker_id else None
        if mark is not None and line.kind in ("speech", "thought"):
            if mark.x <= 0.38:
                anchor = "top-left" if mark.y >= 0.5 else "bottom-left"
            elif mark.x >= 0.62:
                anchor = "top-right" if mark.y >= 0.5 else "bottom-right"
            else:
                anchor = "top" if mark.y >= 0.5 else "bottom"
            adapted.append(line.model_copy(update={"anchor": anchor}))
        else:
            adapted.append(line)
    return adapted


def render_panel_sketch(
    *,
    width: int,
    height: int,
    panel: Panel | None,
    specification: PanelImageSpecification | None,
    script_lines: list[Dialogue],
    bible: VisualBible,
    language: str = "en",
) -> Image.Image:
    """Draw one panel mockup: character shapes, labels and dialogue bubbles."""
    width, height = max(24, int(width)), max(24, int(height))
    image = Image.new("RGB", (width, height), PANEL_FILL)
    draw = ImageDraw.Draw(image)
    marks = character_marks(panel, specification, bible)
    palette = _palette(bible.global_rules.palette)

    # Plan the bubbles first so character labels and the panel tag can avoid
    # them. Bubbles are drawn last, over the figures, as on a finished page.
    plans = []
    if script_lines:
        speaker_points = {
            mark.character_id: (int(mark.x * width), int(mark.y * height))
            for mark in marks
        }
        avoid_rects = character_avoid_rects(
            (0, 0, width, height),
            [(mark.x, mark.y, mark.scale) for mark in marks],
        )
        focus_rects = [
            (
                int(width * 0.30),
                int(height * 0.28),
                int(width * 0.70),
                int(height * 0.72),
            )
        ]
        plans = plan_bubbles(
            (0, 0, width, height),
            _adapt_lines(script_lines, marks),
            language=language,
            speaker_points=speaker_points,
            avoid_rects=avoid_rects,
            focus_rects=focus_rects,
        )

    occupied = [plan.rect for plan in plans]
    tag_rect = _draw_panel_tag(
        draw, panel, width, height, language, avoid=occupied
    )
    if tag_rect is not None:
        occupied.append(tag_rect)
    for index, mark in enumerate(marks):
        label_rect = _draw_character(
            draw,
            mark,
            width,
            height,
            _character_colours(mark.character_id, index, palette),
            language,
            avoid=occupied,
        )
        if label_rect is not None:
            occupied.append(label_rect)

    if plans:
        draw_bubbles(draw, plans, language=language)

    draw.rectangle(
        (0, 0, width - 1, height - 1),
        outline=INK,
        width=max(2, min(width, height) // 180),
    )
    return image


def render_storyboard_page(
    *,
    layout: PageLayout,
    storyboard: Storyboard,
    script: ComicScript,
    specifications: list[PanelImageSpecification],
    bible: VisualBible,
    language: str = "en",
    dpi: int = 150,
) -> RenderedSketchPage:
    """Draw every panel in its real page rectangle and return the page image."""
    width, height = page_pixels(layout.orientation, dpi)
    canvas = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(canvas)
    boxes = panel_boxes(layout, width, height)
    panels = {panel.id: panel for panel in storyboard.panels}
    specs = {spec.panel_id: spec for spec in specifications}

    for placement in layout.panels:
        box = boxes[placement.panel_id]
        panel_image = render_panel_sketch(
            width=box[2] - box[0],
            height=box[3] - box[1],
            panel=panels.get(placement.panel_id),
            specification=specs.get(placement.panel_id),
            script_lines=script.lines_for(placement.panel_id),
            bible=bible,
            language=language,
        )
        canvas.paste(panel_image, (box[0], box[1]))

    margin = int(layout.margin * min(width, height))
    font = load_font(max(10, int(min(width, height) * 0.012)), language=language)
    draw.text(
        (width // 2, height - margin // 2),
        str(layout.page_number),
        font=font,
        fill=MUTED,
        anchor="mm",
    )
    return RenderedSketchPage(
        image=canvas, boxes=boxes, width=width, height=height
    )
