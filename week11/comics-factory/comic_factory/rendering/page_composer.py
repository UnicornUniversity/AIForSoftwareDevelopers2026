"""Assemble a finished comic page: panels, borders, lettering, page number."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from ..config import PAGE_SIZE_PX
from ..schemas import ComicScript, PageLayout
from .fonts import load_font
from .panel_renderer import BLACK, draw_border, fit_panel
from .speech_bubbles import BubblePlan, draw_bubbles, plan_bubbles

WHITE = (255, 255, 255)
PAGE_NUMBER = (90, 90, 90)


@dataclass
class PageComposition:
    page_id: str
    page_number: int
    path: Path
    width_px: int
    height_px: int
    bubbles: list[BubblePlan] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)


def page_pixels(orientation: str, dpi: int) -> tuple[int, int]:
    base_width, base_height = PAGE_SIZE_PX.get(orientation, PAGE_SIZE_PX["portrait"])
    scale = dpi / 150.0
    return int(round(base_width * scale)), int(round(base_height * scale))


def character_avoid_rects(
    panel_box: tuple[int, int, int, int],
    marks: list[tuple[float, float, float]],
) -> list[tuple[int, int, int, int]]:
    """Approximate head and body zones where a bubble should not sit.

    ``marks`` are ``(x, y, scale)`` positions from the Visual Director, in
    normalized panel coordinates. The generated artwork follows those prompts,
    so these rectangles keep lettering off faces and torsos. The head zone is
    listed twice so the planner values a clear face more than a clear torso.
    """
    x0, y0, x1, y1 = panel_box
    width = max(1, x1 - x0)
    height = max(1, y1 - y0)
    pad = max(6, int(min(width, height) * 0.015))
    rects: list[tuple[int, int, int, int]] = []
    for nx, ny, scale in marks:
        cx = x0 + nx * width
        cy = y0 + ny * height
        figure_h = max(30.0, min(height * 0.34 * scale, height * 0.62))
        body_w = max(16.0, figure_h * 0.42)
        head_r = max(7.0, figure_h * 0.15)
        body_top = cy - figure_h * 0.18
        body_bottom = cy + figure_h * 0.42
        head_cy = body_top - head_r
        face = (
            int(cx - head_r * 1.8 - pad),
            int(head_cy - head_r * 1.8 - pad),
            int(cx + head_r * 1.8 + pad),
            int(head_cy + head_r * 1.8 + pad),
        )
        body = (
            int(cx - body_w * 0.8 - pad),
            int(body_top - pad),
            int(cx + body_w * 0.8 + pad),
            int(body_bottom + pad),
        )
        rects.extend([face, face, body])
    return rects


def panel_boxes(
    layout: PageLayout, width: int, height: int
) -> dict[str, tuple[int, int, int, int]]:
    """Pixel rectangle for every panel, after page margins and gutters.

    The storyboard mockup uses the same geometry as the finished page, so a
    mockup predicts where the artwork and its lettering will land.
    """
    margin = int(layout.margin * min(width, height))
    content = (margin, margin, width - margin, height - margin)
    content_w = content[2] - content[0]
    content_h = content[3] - content[1]
    gutter = int(layout.gutter * min(content_w, content_h))
    boxes: dict[str, tuple[int, int, int, int]] = {}
    for placement in layout.panels:
        raw = (
            content[0] + int(placement.x * content_w),
            content[1] + int(placement.y * content_h),
            content[0] + int((placement.x + placement.w) * content_w),
            content[1] + int((placement.y + placement.h) * content_h),
        )
        inset = gutter // 2
        box = (raw[0] + inset, raw[1] + inset, raw[2] - inset, raw[3] - inset)
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            box = raw
        boxes[placement.panel_id] = box
    return boxes


def compose_page(
    *,
    page_id: str,
    layout: PageLayout,
    script: ComicScript,
    panel_images: dict[str, str | Path | None],
    output_path: str | Path,
    dpi: int = 150,
    language: str = "en",
    panel_marks: dict[str, list[tuple[str, float, float, float]]] | None = None,
) -> PageComposition:
    width, height = page_pixels(layout.orientation, dpi)
    canvas = Image.new("RGB", (width, height), WHITE)
    draw = ImageDraw.Draw(canvas)
    issues: list[dict] = []

    boxes = panel_boxes(layout, width, height)
    margin = int(layout.margin * min(width, height))

    for placement in layout.panels:
        box = boxes[placement.panel_id]

        image_path = panel_images.get(placement.panel_id)
        if image_path is None or not Path(image_path).exists():
            issues.append(
                {"code": "missing_panel_image", "panel_id": placement.panel_id}
            )
        panel = fit_panel(
            image_path,
            (box[2] - box[0], box[3] - box[1]),
            label=placement.panel_id,
            language=language,
        )
        draw_border(panel, width=max(2, min(width, height) // 500))
        canvas.paste(panel, (box[0], box[1]))

    # Lettering is drawn last so no panel pastes over it.
    all_bubbles: list[BubblePlan] = []
    for placement in layout.panels:
        box = boxes[placement.panel_id]
        lines = script.lines_for(placement.panel_id)
        marks = (panel_marks or {}).get(placement.panel_id, [])
        panel_width = max(1, box[2] - box[0])
        panel_height = max(1, box[3] - box[1])
        avoid_rects = character_avoid_rects(
            box, [(x, y, scale) for _, x, y, scale in marks]
        )
        # The middle of a panel is where the focal action and important props
        # live. Keep lettering off it unless no other spot is free.
        focus_rects = [
            (
                box[0] + int(panel_width * 0.30),
                box[1] + int(panel_height * 0.28),
                box[0] + int(panel_width * 0.70),
                box[1] + int(panel_height * 0.72),
            )
        ]
        speaker_points = {
            character_id: (
                box[0] + int(x * panel_width),
                box[1] + int(y * panel_height),
            )
            for character_id, x, y, _scale in marks
        }
        plans = plan_bubbles(
            box,
            lines,
            language=language,
            avoid_rects=avoid_rects,
            focus_rects=focus_rects,
            speaker_points=speaker_points,
        )
        draw_bubbles(draw, plans, language=language)
        for plan in plans:
            if plan.overflow:
                issues.append(
                    {
                        "code": "text_overflow",
                        "panel_id": placement.panel_id,
                        "line_id": plan.line_id,
                    }
                )
            if plan.crowded:
                issues.append(
                    {
                        "code": "bubble_crowding",
                        "panel_id": placement.panel_id,
                        "line_id": plan.line_id,
                    }
                )
            if plan.covers_character:
                issues.append(
                    {
                        "code": "bubble_covers_character",
                        "panel_id": placement.panel_id,
                        "line_id": plan.line_id,
                    }
                )
            if plan.covers_focus:
                issues.append(
                    {
                        "code": "bubble_covers_focus",
                        "panel_id": placement.panel_id,
                        "line_id": plan.line_id,
                    }
                )
        all_bubbles.extend(plans)

    number_font = load_font(max(10, int(min(width, height) * 0.012)), language=language)
    draw.text(
        (width // 2, height - margin // 2),
        str(layout.page_number),
        font=number_font,
        fill=PAGE_NUMBER,
        anchor="mm",
    )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, "PNG", optimize=True)
    return PageComposition(
        page_id=page_id,
        page_number=layout.page_number,
        path=output_path,
        width_px=width,
        height_px=height,
        bubbles=all_bubbles,
        issues=issues,
    )
