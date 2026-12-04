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


def compose_page(
    *,
    page_id: str,
    layout: PageLayout,
    script: ComicScript,
    panel_images: dict[str, str | Path | None],
    output_path: str | Path,
    dpi: int = 150,
    language: str = "en",
) -> PageComposition:
    width, height = page_pixels(layout.orientation, dpi)
    canvas = Image.new("RGB", (width, height), WHITE)
    draw = ImageDraw.Draw(canvas)
    issues: list[dict] = []

    margin = int(layout.margin * min(width, height))
    content = (margin, margin, width - margin, height - margin)
    content_w = content[2] - content[0]
    content_h = content[3] - content[1]
    gutter = int(layout.gutter * min(content_w, content_h))

    panel_boxes: dict[str, tuple[int, int, int, int]] = {}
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
        panel_boxes[placement.panel_id] = box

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
        box = panel_boxes[placement.panel_id]
        lines = script.lines_for(placement.panel_id)
        plans = plan_bubbles(box, lines, language=language)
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
