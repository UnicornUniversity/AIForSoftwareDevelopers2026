"""Areas 9, 10 and 11: panel fitting, bubble placement, page and PDF output."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pypdf import PdfReader

from comic_factory.config import PAGE_SIZE_PX
from comic_factory.rendering.panel_renderer import fit_panel
from comic_factory.rendering.page_composer import compose_page
from comic_factory.rendering.pdf_exporter import export_pdf
from comic_factory.rendering.speech_bubbles import plan_bubbles
from comic_factory.rendering.storyboard_sketch import character_marks
from comic_factory.schemas import (
    CharacterVisual,
    ComicScript,
    Dialogue,
    PageLayout,
    Panel,
    PanelImageSpecification,
    PanelPlacement,
    PanelScript,
    VisualBible,
)


def _panel_box() -> tuple[int, int, int, int]:
    return (20, 20, 620, 420)


def _overlap(a, b) -> int:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0


def _line(
    index: int,
    text: str,
    kind: str = "speech",
    anchor: str = "top-left",
    panel_id: str = "panel-001",
    speaker_id: str = "char-001",
) -> Dialogue:
    return Dialogue(
        id=f"dlg-{index:03d}",
        panel_id=panel_id,
        kind=kind,
        speaker_id=speaker_id if kind in ("speech", "thought") else None,
        text=text,
        anchor=anchor,
        tail="down",
    )


def test_fit_panel_is_exact_and_missing_images_get_a_placeholder(tmp_path):
    source = tmp_path / "art.png"
    Image.new("RGB", (1024, 1536), (40, 80, 120)).save(source)
    fitted = fit_panel(source, (300, 200))
    assert fitted.size == (300, 200)
    placeholder = fit_panel(tmp_path / "absent.png", (120, 90), label="panel-009")
    assert placeholder.size == (120, 90)


def test_bubbles_stay_inside_the_panel_and_do_not_overlap():
    lines = [
        _line(1, "We should keep moving before dark."),
        _line(2, "Did you hear that sound?", anchor="top-right"),
        _line(3, "The path narrows here.", kind="narration", anchor="bottom-left"),
    ]
    plans = plan_bubbles(_panel_box(), lines)
    assert len(plans) == 3
    x0, y0, x1, y1 = _panel_box()
    for plan in plans:
        assert x0 <= plan.rect[0] < plan.rect[2] <= x1
        assert y0 <= plan.rect[1] < plan.rect[3] <= y1
        assert plan.font_size >= 8
        assert not plan.overflow
    for index, first in enumerate(plans):
        for second in plans[index + 1 :]:
            assert _overlap(first.rect, second.rect) == 0


def test_overlong_text_is_reported_not_silently_clipped():
    # 595 characters is within the script contract but far too much for a
    # 240x180 panel, so the renderer must flag it rather than clip silently.
    plan = plan_bubbles((20, 20, 260, 200), [_line(1, "word " * 119)])[0]
    assert plan.overflow is True


def test_unicode_text_wraps_without_error():
    for text in ("Красная Шапочка идёт через лес.", "小红帽穿过森林。", "Grüße aus dem Wald"):
        plans = plan_bubbles(_panel_box(), [_line(1, text)])
        assert plans[0].wrapped
        assert "".join(plans[0].wrapped).replace(" ", "")
        assert plans[0].font_size >= 8


def test_bubble_moves_away_from_a_character_zone():
    line = _line(1, "Hello there.", anchor="top-left")
    avoid = [(0, 0, 220, 180)]
    plan = plan_bubbles((0, 0, 400, 300), [line], avoid_rects=avoid)[0]
    assert not _overlap(plan.rect, avoid[0])
    assert plan.anchor_used != "top-left"


def test_speech_bubble_follows_its_speaker_across_a_two_shot():
    line = _line(1, "Where are you going?", speaker_id="char-002")
    points = {"char-001": (60, 150), "char-002": (340, 150)}
    plan = plan_bubbles((0, 0, 400, 300), [line], speaker_points=points)[0]
    centre_x = (plan.rect[0] + plan.rect[2]) / 2
    assert centre_x > 200
    assert plan.tail
    assert plan.tail[-1][0] > centre_x


def test_camera_distance_puts_the_face_zone_up_in_a_close_up():
    spec = PanelImageSpecification(
        panel_id="panel-001",
        prompt="Medium close-up.",
        camera_distance="medium close-up",
        character_positions={"char-001": "centre-left, half turned"},
    )
    panel = Panel(
        id="panel-001",
        scene_id="scene-001",
        index=1,
        description="The girl answers.",
        character_ids=["char-001"],
    )
    bible = VisualBible(
        id="bible-001",
        source_story_id="story-001",
        characters=[CharacterVisual(character_id="char-001", name="Girl")],
    )
    mark = character_marks(panel, spec, bible)[0]
    assert mark.y < 0.55


def test_character_marks_push_lettering_away_from_faces(tmp_path):
    layout = PageLayout(
        id="layout-001",
        page_number=1,
        panels=[PanelPlacement(panel_id="panel-001", x=0, y=0, w=1, h=1)],
    )
    script = ComicScript(
        id="script-001",
        source_storyboard_id="storyboard-001",
        panels=[
            PanelScript(
                panel_id="panel-001",
                lines=[_line(1, "Hello there.", anchor="top-left")],
            )
        ],
    )
    image = tmp_path / "panel-001.png"
    Image.new("RGB", (512, 512), (90, 110, 90)).save(image)
    composition = compose_page(
        page_id="page-001",
        layout=layout,
        script=script,
        panel_images={"panel-001": image},
        output_path=tmp_path / "page.png",
        panel_marks={"panel-001": [("char-001", 0.25, 0.25, 1.0)]},
    )
    assert composition.bubbles
    assert composition.bubbles[0].anchor_used != "top-left"


def test_thought_bubbles_get_a_circle_tail():
    plan = plan_bubbles(_panel_box(), [_line(1, "I have a bad feeling.", kind="thought")])[0]
    assert plan.tail == []
    assert len(plan.tail_circles) == 3


def test_compose_page_writes_a_readable_page(tmp_path):
    layout = PageLayout(
        id="layout-001",
        page_number=1,
        panels=[
            PanelPlacement(panel_id="panel-001", x=0.0, y=0.0, w=1.0, h=0.55),
            PanelPlacement(panel_id="panel-002", x=0.0, y=0.58, w=1.0, h=0.42),
        ],
    )
    script = ComicScript(
        id="script-001",
        source_storyboard_id="storyboard-001",
        panels=[
            PanelScript(panel_id="panel-001", lines=[_line(1, "We keep moving.")]),
            PanelScript(
                panel_id="panel-002",
                lines=[
                    _line(
                        2,
                        "Look out!",
                        anchor="top-right",
                        panel_id="panel-002",
                    )
                ],
            ),
        ],
    )
    images = {}
    for panel_id, colour in (("panel-001", (60, 90, 60)), ("panel-002", (90, 60, 60))):
        path = tmp_path / f"{panel_id}.png"
        Image.new("RGB", (512, 512), colour).save(path)
        images[panel_id] = path
    output = tmp_path / "page_001.png"
    composition = compose_page(
        page_id="page-001",
        layout=layout,
        script=script,
        panel_images=images,
        output_path=output,
        dpi=150,
    )
    assert output.exists()
    assert (composition.width_px, composition.height_px) == PAGE_SIZE_PX["portrait"]
    assert len(composition.bubbles) == 2
    assert not composition.issues
    with Image.open(output) as page:
        assert page.size == PAGE_SIZE_PX["portrait"]
        assert page.convert("L").getextrema() != (255, 255)


def test_landscape_page_uses_a4_landscape_pixels(tmp_path):
    layout = PageLayout(
        id="layout-001",
        page_number=1,
        orientation="landscape",
        margin=0.05,
        gutter=0.02,
        panels=[PanelPlacement(panel_id="panel-001", x=0, y=0, w=1, h=1)],
    )
    script = ComicScript(
        id="script-001",
        source_storyboard_id="storyboard-001",
        panels=[PanelScript(panel_id="panel-001", lines=[])],
    )
    composition = compose_page(
        page_id="page-001",
        layout=layout,
        script=script,
        panel_images={},
        output_path=tmp_path / "landscape.png",
    )
    assert (composition.width_px, composition.height_px) == PAGE_SIZE_PX["landscape"]
    assert composition.width_px > composition.height_px


def test_missing_panel_image_is_reported_on_the_page(tmp_path):
    layout = PageLayout(
        id="layout-001",
        page_number=1,
        panels=[PanelPlacement(panel_id="panel-001", x=0, y=0, w=1, h=1)],
    )
    script = ComicScript(
        id="script-001",
        source_storyboard_id="storyboard-001",
        panels=[PanelScript(panel_id="panel-001", lines=[])],
    )
    composition = compose_page(
        page_id="page-001",
        layout=layout,
        script=script,
        panel_images={"panel-001": tmp_path / "missing.png"},
        output_path=tmp_path / "page.png",
    )
    assert any(issue["code"] == "missing_panel_image" for issue in composition.issues)


def test_pdf_has_one_page_per_image(tmp_path):
    pages = []
    for number, colour in ((1, (200, 180, 160)), (2, (160, 180, 200))):
        path = tmp_path / f"page_{number}.png"
        Image.new("RGB", (600, 850), colour).save(path)
        pages.append(path)
    pdf = export_pdf(pages, tmp_path / "comic.pdf", dpi=150)
    assert pdf.exists() and pdf.stat().st_size > 0
    reader = PdfReader(str(pdf))
    assert len(reader.pages) == 2


def test_bubble_shrinks_into_space_left_by_a_character():
    text = "We should leave before the storm reaches the village."
    free = plan_bubbles((0, 0, 400, 300), [_line(1, text)])[0]
    blocked = plan_bubbles(
        (0, 0, 400, 300),
        [_line(1, text)],
        avoid_rects=[(0, 0, 400, 245)],
    )[0]
    assert blocked.character_overlap_area == 0
    assert blocked.rect[1] >= 245
    assert blocked.font_size <= free.font_size


def test_bubble_reports_an_unavoidable_character_overlap():
    plan = plan_bubbles(
        (0, 0, 200, 150),
        [_line(1, "Hello there.")],
        avoid_rects=[(0, 0, 200, 150)],
    )[0]
    assert plan.covers_character
    assert plan.character_overlap_area > 0


def test_bubbles_prefer_the_corners_away_from_the_focal_centre():
    centre = (100, 70, 300, 230)
    plans = plan_bubbles(
        (0, 0, 400, 300),
        [_line(1, "Stay close."), _line(2, "Look out!", anchor="top-right")],
        avoid_rects=[centre],
    )
    assert all(_overlap(plan.rect, centre) == 0 for plan in plans)
