"""Agent 7 — Page Layout Designer, with a deterministic fallback template.

The model arranges panels freely, but a comic must still ship if that call
fails validation twice. `fallback_layouts` is a fixed set of variable-size
templates, clearly marked `source="fallback"` so the UI and QA can say so.
"""

from __future__ import annotations

import math

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicConfiguration,
    ComicScript,
    PageLayout,
    PageLayoutBundle,
    PanelPlacement,
    Storyboard,
)
from .base import block

_GAP = 0.015


def _compose(row_specs: list[tuple[float, int]], gap: float = _GAP) -> list[tuple[float, float, float, float]]:
    """Build a variable-row template from (weight, columns) rows."""
    rows = len(row_specs)
    available = 1.0 - gap * (rows - 1)
    total_weight = sum(weight for weight, _ in row_specs) or 1.0
    rects: list[tuple[float, float, float, float]] = []
    y = 0.0
    for weight, columns in row_specs:
        height = available * weight / total_weight
        cell_width = (1.0 - gap * (columns - 1)) / columns
        for column in range(columns):
            x = column * (cell_width + gap)
            rects.append((round(x, 4), round(y, 4), round(cell_width, 4), round(height, 4)))
        y += height + gap
    return rects


def _template(count: int) -> list[tuple[float, float, float, float]]:
    if count <= 1:
        return [(0.0, 0.0, 1.0, 1.0)]
    if count == 2:
        return _compose([(1, 1), (1, 1)])
    if count == 3:
        return _compose([(0.8, 1), (1.2, 2)])
    if count == 4:
        return _compose([(1, 2), (1, 2)])
    if count == 5:
        return _compose([(0.9, 1), (1, 2), (1, 2)])
    if count == 6:
        return _compose([(1, 2), (1, 2), (1, 2)])
    if count == 7:
        return _compose([(0.9, 1), (1, 2), (1, 2), (1, 2)])
    if count == 8:
        return _compose([(1, 2), (1, 2), (1, 2), (1, 2)])
    columns = 3
    rows = math.ceil(count / columns)
    rects = _compose([(1, columns)] * rows)
    return rects[:count]


def _partition(total: int, pages: int) -> list[int]:
    base, remainder = divmod(total, pages)
    counts = [base + 1] * remainder + [base] * (pages - remainder)
    return [count for count in counts if count > 0]


def fallback_layouts(
    panel_ids: list[str], configuration: ComicConfiguration
) -> list[PageLayout]:
    """Deterministic variable-size layouts when the model cannot deliver."""
    total = len(panel_ids)
    if total == 0:
        return []
    pages = max(math.ceil(total / 9), min(configuration.target_pages, total))
    counts = _partition(total, pages)

    layouts: list[PageLayout] = []
    cursor = 0
    for page_number, count in enumerate(counts, start=1):
        ids = panel_ids[cursor : cursor + count]
        cursor += count
        placements = [
            PanelPlacement(panel_id=panel_id, x=x, y=y, w=w, h=h)
            for panel_id, (x, y, w, h) in zip(ids, _template(count))
        ]
        layouts.append(
            PageLayout(
                id=f"layout-{page_number:03d}",
                page_number=page_number,
                orientation=configuration.orientation,
                panels=placements,
                source="fallback",
            )
        )
    return layouts


class LayoutDesigner:
    role = "layout_designer"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def design(
        self,
        storyboard: Storyboard,
        script: ComicScript,
        configuration: ComicConfiguration,
        *,
        notes: str = "",
    ) -> list[PageLayout]:
        ordered = storyboard.ordered_panels()
        panel_view = [
            {
                "id": panel.id,
                "beat": panel.beat,
                "description": panel.description,
                "lines": len(script.lines_for(panel.id)),
            }
            for panel in ordered
        ]
        user = (
            "Set layout ids to layout-001.. and page_number 1..N. Assign every "
            "panel exactly once, in this order.\n"
            f"{block('PANELS IN READING ORDER', panel_view)}\n"
            f"{block('COMIC CONFIGURATION', configuration.model_dump(mode='json'))}\n"
            f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}"
        )

        expected = [panel.id for panel in ordered]

        def check(bundle: PageLayoutBundle) -> None:
            layouts = sorted(bundle.layouts, key=lambda layout: layout.page_number)
            numbers = [layout.page_number for layout in layouts]
            if numbers != list(range(1, len(layouts) + 1)):
                raise ValueError(
                    f"page numbers must be 1..N in order, got {numbers}"
                )
            if len(layouts) > configuration.target_pages + 4:
                raise ValueError(
                    f"{len(layouts)} pages is far beyond the target of "
                    f"{configuration.target_pages}"
                )
            for layout in layouts:
                if layout.orientation != configuration.orientation:
                    raise ValueError(
                        f"page {layout.page_number} orientation must be "
                        f"{configuration.orientation!r}"
                    )
                if len(layout.panels) > 9:
                    raise ValueError(
                        f"page {layout.page_number} has {len(layout.panels)} panels; "
                        f"at most 9 stay legible"
                    )
            flattened = [
                panel_id
                for layout in layouts
                for panel_id in layout.ordered_panel_ids()
            ]
            if flattened != expected:
                raise ValueError(
                    "pages must contain every panel once, in storyboard reading "
                    f"order. Expected {expected}, got {flattened}"
                )

        bundle = request_model(
            self.llm,
            PageLayoutBundle,
            system=prompts.layout_designer(),
            user=user,
            stage="page_layout",
            temperature=0.4,
            max_tokens=6000,
            extra_check=check,
        )
        return sorted(bundle.layouts, key=lambda layout: layout.page_number)
