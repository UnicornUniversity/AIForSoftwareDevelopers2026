"""Storyboard mockups: deterministic page and panel sketches before artwork.

This is the visual half of the storyboard checkpoint. It draws the layout, the
character positions the Visual Director specified, and the script's dialogue,
then writes the PNGs into the project. No text model and no image model are
involved, so the checkpoint costs nothing to render and can be re-run freely.
"""

from __future__ import annotations

from ..rendering.storyboard_sketch import render_storyboard_page
from ..schemas import (
    ComicScript,
    PageLayout,
    PageLayoutBundle,
    PanelImageSpecification,
    PanelSpecificationBundle,
    Storyboard,
    StoryboardPagePreview,
    StoryboardPanelPreview,
    StoryboardPreviewBundle,
    VisualBible,
)
from ..storage import ProjectStore
from ..styles import artifact_name


class StoryboardSketch:
    role = "storyboard_sketch"

    @classmethod
    def from_store(
        cls,
        store: ProjectStore,
        project_id: str,
        *,
        language: str = "en",
        dpi: int = 150,
        style_key: str = "",
    ) -> StoryboardPreviewBundle | None:
        """Render mockups for a project that reached a gate before they existed."""
        storyboard = store.load_artifact(
            project_id, "storyboard", "storyboard", Storyboard
        )
        script = store.load_artifact(
            project_id, "storyboard", "comic_script", ComicScript
        )
        layouts = store.load_artifact(
            project_id, "layout", "page_layout", PageLayoutBundle
        )
        project = store.load_project(project_id)
        styles = project.source.effective_styles()
        if not style_key:
            style_key = styles[0].key if styles else ""
        specs = (
            store.load_artifact(
                project_id,
                "layout",
                artifact_name("panel_specifications", style_key),
                PanelSpecificationBundle,
            )
            if style_key
            else None
        ) or store.load_artifact(
            project_id, "layout", "panel_specifications", PanelSpecificationBundle
        )
        bible = (
            store.load_artifact(
                project_id,
                "creative",
                artifact_name("visual_bible", style_key),
                VisualBible,
            )
            if style_key
            else None
        ) or store.load_artifact(
            project_id, "creative", "visual_bible", VisualBible
        )
        if not all((storyboard, script, layouts, specs, bible)):
            return None
        return cls().compose(
            layouts=layouts.layouts,
            storyboard=storyboard,
            script=script,
            specifications=specs.specifications,
            bible=bible,
            store=store,
            project_id=project_id,
            language=language,
            dpi=dpi,
            style_key=style_key,
        )

    def compose(
        self,
        *,
        layouts: list[PageLayout],
        storyboard: Storyboard,
        script: ComicScript,
        specifications: list[PanelImageSpecification],
        bible: VisualBible,
        store: ProjectStore,
        project_id: str,
        language: str = "en",
        dpi: int = 150,
        style_key: str = "",
    ) -> StoryboardPreviewBundle:
        project_dir = store.project_dir(project_id)
        pages: list[StoryboardPagePreview] = []
        panels: list[StoryboardPanelPreview] = []

        for layout in sorted(layouts, key=lambda item: item.page_number):
            rendered = render_storyboard_page(
                layout=layout,
                storyboard=storyboard,
                script=script,
                specifications=specifications,
                bible=bible,
                language=language,
                dpi=dpi,
            )
            prefix = f"layout/storyboard_pages/{style_key}/" if style_key else "layout/storyboard_pages/"
            page_rel = f"{prefix}page_{layout.page_number:03d}.png"
            page_path = project_dir / page_rel
            page_path.parent.mkdir(parents=True, exist_ok=True)
            rendered.image.save(page_path, "PNG", optimize=True)
            pages.append(
                StoryboardPagePreview(
                    page_id=f"sketch-{layout.page_number:03d}",
                    page_number=layout.page_number,
                    path=page_rel,
                    width_px=rendered.width,
                    height_px=rendered.height,
                    panel_ids=[
                        placement.panel_id for placement in layout.panels
                    ],
                )
            )

            for placement in layout.panels:
                box = rendered.boxes[placement.panel_id]
                panel_prefix = (
                    f"layout/storyboard_panels/{style_key}/"
                    if style_key
                    else "layout/storyboard_panels/"
                )
                panel_rel = f"{panel_prefix}{placement.panel_id}.png"
                panel_path = project_dir / panel_rel
                panel_path.parent.mkdir(parents=True, exist_ok=True)
                rendered.image.crop(box).save(
                    panel_path, "PNG", optimize=True
                )
                panels.append(
                    StoryboardPanelPreview(
                        panel_id=placement.panel_id,
                        path=panel_rel,
                        width_px=max(0, box[2] - box[0]),
                        height_px=max(0, box[3] - box[1]),
                    )
                )

        return StoryboardPreviewBundle(pages=pages, panels=panels)
