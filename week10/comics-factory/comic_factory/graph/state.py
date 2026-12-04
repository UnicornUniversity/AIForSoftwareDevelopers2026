"""The graph state.

Everything here is JSON/msgpack-serializable, because LangGraph writes it to
the checkpointer between runs. Pydantic objects travel as ``model_dump`` dicts
and are re-validated by the node that needs them; that keeps checkpoint
upgrades and schema errors explicit instead of hidden behind pickles.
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
    reference_paths: list[str]

    # Artifacts, as JSON-ready dicts.
    story_analysis: dict[str, Any]
    reference_analysis: dict[str, Any]
    style_specification: dict[str, Any]
    creative_direction: dict[str, Any]
    storyboard: dict[str, Any]
    comic_script: dict[str, Any]
    visual_bible: dict[str, Any]
    character_references: list[dict[str, Any]]
    layouts: list[dict[str, Any]]
    visual_specs: list[dict[str, Any]]
    image_results: list[dict[str, Any]]
    pages: list[dict[str, Any]]
    lettering_report: dict[str, Any]
    quality_report: dict[str, Any]

    # Human-in-the-loop controls.
    revision_feedback: dict[str, str]
    regenerate_panels: list[str]
    artwork_feedback: str
    force_regenerate: bool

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
    reference_paths: list[str],
) -> ComicState:
    return ComicState(
        project_id=project_id,
        stage="created",
        next_action="input_analysis",
        language=str(configuration.get("language", "en")),
        source_title=source_title,
        brief=brief,
        configuration=configuration,
        reference_paths=reference_paths,
        revision_feedback={},
        regenerate_panels=[],
        artwork_feedback="",
        force_regenerate=False,
        warnings=[],
    )
