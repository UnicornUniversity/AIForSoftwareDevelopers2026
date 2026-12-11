"""Area 7: layout geometry, ordering and the deterministic fallback."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from comic_factory.agents.layout_designer import LayoutDesigner, fallback_layouts
from comic_factory.llm.client import FakeLLM
from comic_factory.llm.structured import StructuredOutputError
from comic_factory.schemas import (
    ComicConfiguration,
    PageLayout,
    PanelPlacement,
)

from .factories import make_script, make_story, make_storyboard
from .helpers import sequence_llm


def test_panel_must_stay_inside_the_page():
    with pytest.raises(ValidationError):
        PanelPlacement(panel_id="panel-001", x=0.8, y=0.1, w=0.3, h=0.2)


def test_panels_must_not_overlap():
    with pytest.raises(ValidationError):
        PageLayout(
            id="layout-001",
            page_number=1,
            panels=[
                PanelPlacement(panel_id="panel-001", x=0.0, y=0.0, w=0.6, h=0.6),
                PanelPlacement(panel_id="panel-002", x=0.3, y=0.3, w=0.5, h=0.5),
            ],
        )


def test_fallback_covers_every_panel_once():
    ids = [f"panel-{index:03d}" for index in range(1, 11)]
    layouts = fallback_layouts(ids, ComicConfiguration(target_pages=3))
    covered = [pid for layout in layouts for pid in layout.ordered_panel_ids()]
    assert sorted(covered) == sorted(ids)
    assert len(covered) == len(ids)
    assert all(layout.source == "fallback" for layout in layouts)
    assert all(len(layout.panels) <= 9 for layout in layouts)


def test_fallback_uses_variable_panel_sizes():
    ids = [f"panel-{index:03d}" for index in range(1, 6)]
    layouts = fallback_layouts(ids, ComicConfiguration(target_pages=1))
    sizes = {
        (round(panel.w, 3), round(panel.h, 3))
        for layout in layouts
        for panel in layout.panels
    }
    assert len(sizes) >= 2


def test_layout_designer_returns_pages_in_order():
    story = make_story()
    board = make_storyboard(story)
    script = make_script(board)
    config = ComicConfiguration(target_pages=2)
    layouts = fallback_layouts([panel.id for panel in board.ordered_panels()], config)
    llm = FakeLLM(
        script={"page_layout": {"layouts": [item.model_dump(mode="json") for item in layouts]}}
    )
    result = LayoutDesigner(llm).design(board, script, config)
    assert [layout.page_number for layout in result] == [1, 2]
    assert all(layout.orientation == "portrait" for layout in result)


def test_layout_designer_rejects_wrong_panel_order():
    story = make_story()
    board = make_storyboard(story)
    script = make_script(board)
    config = ComicConfiguration(target_pages=2)
    layouts = fallback_layouts([panel.id for panel in board.ordered_panels()], config)
    data = [item.model_dump(mode="json") for item in layouts]
    first_page = data[0]["panels"]
    first_page[0]["panel_id"], first_page[1]["panel_id"] = (
        first_page[1]["panel_id"],
        first_page[0]["panel_id"],
    )
    llm = sequence_llm({"layouts": data})
    with pytest.raises(StructuredOutputError):
        LayoutDesigner(llm).design(board, script, config)
    assert len(llm.calls) == 3


def test_reading_order_respects_direction():
    layout = PageLayout(
        id="layout-001",
        page_number=1,
        reading_direction="rtl",
        panels=[
            PanelPlacement(panel_id="panel-001", x=0.0, y=0.0, w=0.4, h=0.4),
            PanelPlacement(panel_id="panel-002", x=0.6, y=0.0, w=0.4, h=0.4),
        ],
    )
    assert layout.ordered_panel_ids() == ["panel-002", "panel-001"]
