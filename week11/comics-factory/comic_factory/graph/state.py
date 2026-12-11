"""The graph state.

Everything here is JSON/msgpack-serializable, because LangGraph writes it to
the checkpointer between runs. Pydantic objects travel as ``model_dump`` dicts
and are re-validated by the node that needs them; that keeps checkpoint
upgrades and schema errors explicit instead of hidden behind pickles.

The story, storyboard, script and layout are shared by every selected style.
Artifacts that depend on a style (its style specification, Visual Bible,
character/background references, panel prompts, panel images, pages and PDF)
are keyed by the style key.
"""

from __future__ import annotations

from typing import Any, TypedDict


class ComicState(TypedDict, total=False):
    project_id: str
    stage: str
    next_action: str
    language: str

    # Inputs copied into the state for previews and re-runs.
    source_title: str
    brief: str
    configuration: dict[str, Any]
    style_description: str
    style_sources: list[dict[str, Any]]

    # Shared artifacts, as JSON-ready dicts.
    story_analysis: dict[str, Any]
    creative_direction: dict[str, Any]
    storyboard: dict[str, Any]
    comic_script: dict[str, Any]
    layouts: list[dict[str, Any]]

    # Per-style artifacts. Keys are the style keys from ``data/styles``.
    style_specifications: dict[str, dict[str, Any]]
    visual_bibles: dict[str, dict[str, Any]]
    visual_specs_by_style: dict[str, list[dict[str, Any]]]
    storyboard_previews_by_style: dict[str, dict[str, Any]]
    character_references_by_style: dict[str, list[dict[str, Any]]]
    background_references_by_style: dict[str, list[dict[str, Any]]]
    image_results_by_style: dict[str, list[dict[str, Any]]]
    pages_by_style: dict[str, list[dict[str, Any]]]
    lettering_reports_by_style: dict[str, dict[str, Any]]
    quality_reports_by_style: dict[str, dict[str, Any]]
    pdf_paths: dict[str, str]

    # Human-in-the-loop controls.
    revision_feedback: dict[str, str]
    regenerate_panels: list[str]
    artwork_feedback: str
    force_regenerate: bool
    regenerate_assets: list[str]
    asset_feedback: str
    force_regenerate_assets: bool

    # Outcome.
    pdf_path: str
    error: str | None
    warnings: list[str]


def initial_state(
    *,
    project_id: str,
    source_title: str,
    brief: str,
    configuration: dict[str, Any],
    style_description: str = "",
    style_sources: list[dict[str, Any]] | None = None,
) -> ComicState:
    return ComicState(
        project_id=project_id,
        stage="created",
        next_action="input_analysis",
        language=str(configuration.get("language", "en")),
        source_title=source_title,
        brief=brief,
        configuration=configuration,
        style_description=style_description,
        style_sources=list(style_sources or []),
        revision_feedback={},
        regenerate_panels=[],
        artwork_feedback="",
        force_regenerate=False,
        regenerate_assets=[],
        asset_feedback="",
        force_regenerate_assets=False,
        warnings=[],
    )
