"""Agent 10 — Lettering and Composition.

Pure deterministic work: crop the artwork to panels, draw borders, place
measured bubbles and captions, number the pages, and report what did not fit.
No model is involved in the readable text.
"""

from __future__ import annotations

from ..rendering.page_composer import compose_page
from ..schemas import (
    ComicScript,
    LetteringIssue,
    LetteringReport,
    Page,
    PageLayout,
    PageLettering,
)
from ..storage import ProjectStore


class LetteringComposition:
    role = "lettering_composition"

    def compose(
        self,
        *,
        layouts: list[PageLayout],
        script: ComicScript,
        store: ProjectStore,
        project_id: str,
        language: str = "en",
        dpi: int = 150,
    ) -> tuple[list[Page], LetteringReport]:
        pages: list[Page] = []
        page_reports: list[PageLettering] = []
        project_dir = store.project_dir(project_id)

        for layout in sorted(layouts, key=lambda item: item.page_number):
            page_id = f"page-{layout.page_number:03d}"
            output_path = store.page_path(project_id, layout.page_number)
            panel_images = {
                placement.panel_id: store.panel_image_path(
                    project_id, placement.panel_id
                )
                for placement in layout.panels
            }
            try:
                composition = compose_page(
                    page_id=page_id,
                    layout=layout,
                    script=script,
                    panel_images=panel_images,
                    output_path=output_path,
                    dpi=dpi,
                    language=language,
                )
            except Exception as exc:
                pages.append(
                    Page(
                        id=page_id,
                        page_number=layout.page_number,
                        layout_id=layout.id,
                        panel_ids=[panel.panel_id for panel in layout.panels],
                        status="failed",
                        error=str(exc),
                    )
                )
                page_reports.append(
                    PageLettering(
                        page_id=page_id,
                        page_number=layout.page_number,
                        issues=[
                            LetteringIssue(
                                code="page_render_failed",
                                panel_id=layout.panels[0].panel_id,
                            )
                        ],
                    )
                )
                continue

            pages.append(
                Page(
                    id=page_id,
                    page_number=layout.page_number,
                    layout_id=layout.id,
                    panel_ids=[panel.panel_id for panel in layout.panels],
                    rendered_path=output_path.relative_to(project_dir).as_posix(),
                    width_px=composition.width_px,
                    height_px=composition.height_px,
                    status="rendered",
                )
            )
            page_reports.append(
                PageLettering(
                    page_id=page_id,
                    page_number=layout.page_number,
                    bubble_count=len(composition.bubbles),
                    smallest_font=min(
                        (bubble.font_size for bubble in composition.bubbles),
                        default=0,
                    ),
                    issues=[
                        LetteringIssue(
                            code=str(issue["code"]),
                            panel_id=issue["panel_id"],
                            line_id=str(issue.get("line_id", "")),
                        )
                        for issue in composition.issues
                    ],
                )
            )

        return pages, LetteringReport(id="lettering-001", pages=page_reports)
