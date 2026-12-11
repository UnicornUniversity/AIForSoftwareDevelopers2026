"""Agent 11 — Comic QA Editor.

Deterministic checks always run. A multimodal pass adds visual findings when a
vision model is configured; if that call fails the deterministic report still
ships. Every finding names the panel or page and the smallest useful fix.
"""

from __future__ import annotations

from pathlib import Path

from ..llm.client import LLMClient, LLMError
from ..llm.structured import StructuredOutputError, request_model
from ..prompts import agents as prompts
from ..schemas import (
    ArtworkReviewBundle,
    ComicScript,
    LetteringReport,
    Page,
    PageLayout,
    QualityCheck,
    QualityReport,
    ReworkItem,
    Storyboard,
    VisualBible,
)
from ..storage import ProjectStore


class ComicQA:
    role = "comic_qa"

    def __init__(self, llm: LLMClient | None = None):
        self.llm = llm

    def review(
        self,
        *,
        storyboard: Storyboard,
        script: ComicScript,
        pages: list[Page],
        layouts: list[PageLayout],
        lettering: LetteringReport,
        bible: VisualBible,
        store: ProjectStore,
        project_id: str,
        language: str = "en",
        style_key: str = "",
        allow_vision: bool = True,
    ) -> QualityReport:
        checks: list[QualityCheck] = []
        rework: list[ReworkItem] = []

        def add_rework(kind: str, target: str, reason: str, action: str) -> None:
            rework.append(
                ReworkItem(
                    id=f"rework-{len(rework) + 1:03d}",
                    kind=kind,  # type: ignore[arg-type]
                    target_id=target,
                    reason=reason,
                    minimal_action=action,
                )
            )

        # 1. Every panel has an image on disk.
        missing_images = [
            panel.id
            for panel in storyboard.panels
            if not store.panel_image_path(
                project_id, panel.id, style_key or None
            ).exists()
        ]
        checks.append(
            QualityCheck(
                name="panel_images",
                status="fail" if missing_images else "pass",
                detail=(
                    f"{len(missing_images)} panel image(s) missing"
                    if missing_images
                    else f"all {len(storyboard.panels)} panels have artwork"
                ),
                affected_ids=missing_images,
            )
        )
        for panel_id in missing_images:
            add_rework(
                "panel_image",
                panel_id,
                "the panel has no generated illustration",
                "regenerate this panel only",
            )

        # 2. Every panel appears exactly once on the pages, in order.
        flattened = [panel_id for page in pages for panel_id in page.panel_ids]
        expected = [panel.id for panel in storyboard.ordered_panels()]
        order_ok = flattened == expected
        checks.append(
            QualityCheck(
                name="page_coverage",
                status="pass" if order_ok else "fail",
                detail=(
                    f"{len(pages)} page(s) cover every panel once, in order"
                    if order_ok
                    else "page panel order does not match the storyboard"
                ),
                affected_ids=[] if order_ok else [panel.id for panel in pages],
            )
        )
        if not order_ok:
            add_rework(
                "layout",
                pages[0].id if pages else "",
                "pages do not carry the panels in storyboard order",
                "re-run the layout designer",
            )

        # 3. Every page rendered.
        failed_pages = [page for page in pages if page.status != "rendered"]
        checks.append(
            QualityCheck(
                name="page_render",
                status="fail" if failed_pages else "pass",
                detail=(
                    f"{len(failed_pages)} page(s) failed to render"
                    if failed_pages
                    else f"{len(pages)} page(s) rendered"
                ),
                affected_ids=[page.id for page in failed_pages],
            )
        )
        for page in failed_pages:
            add_rework(
                "lettering",
                page.id,
                page.error or "the page did not render",
                "re-render this page",
            )

        # 4. Bubble text fits and stays readable.
        overflow = lettering.overflow_issues
        crowded = [
            issue
            for page in lettering.pages
            for issue in page.issues
            if issue.code == "bubble_crowding"
        ]
        checks.append(
            QualityCheck(
                name="text_fit",
                status="fail" if overflow else ("warn" if crowded else "pass"),
                detail=(
                    f"{len(overflow)} bubble(s) cannot fit their panel"
                    if overflow
                    else (
                        f"{len(crowded)} bubble(s) are tight"
                        if crowded
                        else "all lettering fits its bubble"
                    )
                ),
                affected_ids=sorted(
                    {issue.line_id or issue.panel_id for issue in overflow + crowded}
                ),
            )
        )
        for issue in overflow:
            add_rework(
                "lettering",
                issue.panel_id,
                f"line {issue.line_id} does not fit its panel",
                "shorten this line or move the bubble",
            )

        covered_characters = [
            issue
            for page in lettering.pages
            for issue in page.issues
            if issue.code == "bubble_covers_character"
        ]
        covered_focus = [
            issue
            for page in lettering.pages
            for issue in page.issues
            if issue.code == "bubble_covers_focus"
        ]
        checks.append(
            QualityCheck(
                name="lettering_clearance",
                status=(
                    "fail"
                    if covered_characters
                    else ("warn" if covered_focus else "pass")
                ),
                detail=(
                    f"{len(covered_characters)} bubble(s) cover a character"
                    if covered_characters
                    else (
                        f"{len(covered_focus)} bubble(s) cover the focal object"
                        if covered_focus
                        else "lettering stays clear of characters and focal objects"
                    )
                ),
                affected_ids=sorted(
                    {
                        issue.line_id or issue.panel_id
                        for issue in covered_characters + covered_focus
                    }
                ),
            )
        )
        for issue in covered_characters:
            add_rework(
                "lettering",
                issue.panel_id,
                f"line {issue.line_id} covers a character",
                "shrink or move this bubble",
            )

        tiny = [
            page.page_id
            for page in lettering.pages
            if page.bubble_count and page.smallest_font and page.smallest_font < 11
        ]
        checks.append(
            QualityCheck(
                name="text_readability",
                status="warn" if tiny else "pass",
                detail=(
                    f"{len(tiny)} page(s) use text below 11 px"
                    if tiny
                    else "bubble text is at least 11 px"
                ),
                affected_ids=tiny,
            )
        )

        # 5. Every speaking character has a canonical reference.
        missing_refs = [
            visual.character_id
            for visual in bible.characters
            if not visual.canonical_reference
        ]
        checks.append(
            QualityCheck(
                name="character_references",
                status="fail" if missing_refs else "pass",
                detail=(
                    f"{len(missing_refs)} character(s) have no canonical portrait"
                    if missing_refs
                    else "every character has a canonical portrait"
                ),
                affected_ids=missing_refs,
            )
        )
        for character_id in missing_refs:
            add_rework(
                "reference",
                character_id,
                "no canonical portrait exists, so continuity is unanchored",
                "regenerate this character reference",
            )

        # 6. Script coverage and attribution (schemas already enforce most).
        script_panels = {entry.panel_id for entry in script.panels}
        unscripted = sorted(
            {panel.id for panel in storyboard.panels} - script_panels
        )
        checks.append(
            QualityCheck(
                name="script_coverage",
                status="fail" if unscripted else "pass",
                detail=(
                    f"{len(unscripted)} panel(s) have no script block"
                    if unscripted
                    else "every panel has a script block"
                ),
                affected_ids=unscripted,
            )
        )

        # 7. Layouts still describe the pages that were rendered.
        layout_by_page = {layout.page_number: layout for layout in layouts}
        mismatched = [
            page.id
            for page in pages
            if layout_by_page.get(page.page_number) is None
            or [p.panel_id for p in layout_by_page[page.page_number].panels]
            != page.panel_ids
        ]
        checks.append(
            QualityCheck(
                name="layout_consistency",
                status="fail" if mismatched else "pass",
                detail=(
                    f"{len(mismatched)} page(s) differ from their layout"
                    if mismatched
                    else "rendered pages match their approved layouts"
                ),
                affected_ids=mismatched,
            )
        )

        # 8. Optional visual review with page images.
        if allow_vision and self.llm is not None and self.llm.supports_vision:
            checks.extend(
                self._visual_review(
                    pages=pages,
                    store=store,
                    project_id=project_id,
                    rework=rework,
                    add_rework=add_rework,
                    language=language,
                )
            )
        elif self.llm is not None:
            checks.append(
                QualityCheck(
                    name="visual_review",
                    status="skipped",
                    detail="no multimodal model configured; visual inspection skipped",
                )
            )

        overall = (
            "revise"
            if any(check.status == "fail" for check in checks) or rework
            else "pass"
        )
        return QualityReport(
            id="quality-001", overall=overall, checks=checks, rework=rework
        )

    def _visual_review(
        self,
        *,
        pages: list[Page],
        store: ProjectStore,
        project_id: str,
        rework: list[ReworkItem],
        add_rework,
        language: str,
    ) -> list[QualityCheck]:
        image_paths = [
            store.path(project_id, page.rendered_path)
            for page in pages
            if page.rendered_path
            and Path(store.path(project_id, page.rendered_path)).exists()
        ]
        if not image_paths:
            return [
                QualityCheck(
                    name="visual_review",
                    status="skipped",
                    detail="no rendered pages were available to inspect",
                )
            ]
        user = (
            f"The comic is in language {language!r}. These are the finished "
            f"pages, in order: page {1}..{len(image_paths)}. Review narrative "
            "continuity, character consistency, dialogue agreement with the "
            "drawing, composition, readability and cropping. Give one review per "
            "problem, naming the page id page-001.. and the smallest correction. "
            "If a page passes, do not invent an issue."
        )
        try:
            assert self.llm is not None
            bundle = request_model(
                self.llm,
                ArtworkReviewBundle,
                system=prompts.qa_editor(),
                user=user,
                stage="artwork_review",
                images=tuple(str(path) for path in image_paths),
                temperature=0.2,
                max_tokens=4000,
                max_repairs=1,
            )
        except (LLMError, StructuredOutputError) as exc:
            return [
                QualityCheck(
                    name="visual_review",
                    status="skipped",
                    detail=f"multimodal review failed: {exc}",
                )
            ]

        problems = [review for review in bundle.reviews if review.verdict == "revise"]
        for review in problems:
            action = {
                "regenerate_panel": "regenerate this panel only",
                "adjust_prompt": "adjust the prompt for this panel",
                "regenerate_reference": "regenerate the character reference",
                "fix_lettering": "move or resize this lettering",
                "fix_layout": "adjust this page layout",
            }.get(review.suggested_action, "inspect this target")
            add_rework(
                "panel_image" if review.target == "panel" else "lettering",
                review.target_id,
                review.notes
                or "; ".join(issue.description for issue in review.issues)
                or "visual review found a defect",
                action,
            )
        return [
            QualityCheck(
                name="visual_review",
                status="fail" if problems else "pass",
                detail=(
                    f"{len(problems)} page/panel issue(s) from visual review"
                    if problems
                    else "visual review found no problems"
                ),
                affected_ids=[review.target_id for review in problems],
            )
        ]
