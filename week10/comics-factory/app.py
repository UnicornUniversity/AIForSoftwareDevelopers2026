"""Streamlit front end for Comic Factory.

The UI renders the graph's state and the checkpoint payloads; it never decides
story content. Approvals are the only thing it sends back, as
``Command(resume=...)`` values, so the three checkpoints stay mandatory.

Run from this folder:

    .venv\\Scripts\\streamlit.exe run app.py
"""

from __future__ import annotations

import io
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import streamlit as st
from langgraph.types import Command
from PIL import Image, ImageDraw

from comic_factory.config import Settings, load_settings
from comic_factory.demo import DEMO_STORY_PATH
from comic_factory.graph.checkpoints import sqlite_checkpointer
from comic_factory.graph.state import initial_state
from comic_factory.graph.workflow import build_workflow, pending_interrupt, project_config
from comic_factory.editing import EditError, update_dialogue
from comic_factory.inputs import InputError, read_document
from comic_factory.schemas import (
    ComicConfiguration,
    ComicScript,
    PageBundle,
    QualityReport,
)
from comic_factory.services import Services, build_services
from comic_factory.storage import ProjectStore, StoreError

STAGE_LABEL = {
    "created": "Created",
    "input_analysis": "Analysing inputs",
    "creative_approval": "Checkpoint 1 — Creative approval",
    "story_production": "Producing storyboard and layout",
    "storyboard_approval": "Checkpoint 2 — Storyboard & layout approval",
    "image_production": "Generating artwork",
    "artwork_approval": "Checkpoint 3 — Artwork approval",
    "assembly": "Assembling pages",
    "complete": "Complete",
    "failed": "Failed",
    "blocked": "Blocked",
}

PROGRESS = {
    "created": 0.02,
    "input_analysis": 0.1,
    "creative_approval": 0.2,
    "story_production": 0.4,
    "storyboard_approval": 0.5,
    "image_production": 0.7,
    "artwork_approval": 0.8,
    "assembly": 0.92,
    "complete": 1.0,
    "failed": 0.0,
    "blocked": 0.0,
}

LANGUAGES = {
    "en": "English",
    "cs": "Čeština",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "ru": "Русский",
    "uk": "Українська",
    "zh": "中文",
    "ja": "日本語",
}


# ---------------------------------------------------------------- services
@st.cache_resource(show_spinner=False)
def _settings() -> Settings:
    return load_settings()


def services_or_stop() -> Services:
    settings = _settings()
    try:
        services = build_services(settings)
    except Exception as exc:
        st.error(f"Cannot start: {type(exc).__name__}: {exc}")
        st.info(
            "Copy .env.example to .env and add a key, or keep "
            "COMIC_FACTORY_MODE=demo in .env to explore the workflow offline."
        )
        st.stop()
    return services


@contextmanager
def graph_session(services: Services) -> Iterator[Any]:
    with sqlite_checkpointer(services.settings.db_path) as saver:
        yield build_workflow(services, saver)


def read_state(services: Services, project_id: str) -> tuple[dict, Any | None]:
    with graph_session(services) as graph:
        snapshot = graph.get_state(project_config(project_id))
        return dict(snapshot.values or {}), pending_interrupt(snapshot)


def advance(
    services: Services,
    project_id: str,
    *,
    start: dict | None = None,
    resume: dict | None = None,
) -> tuple[dict, Any | None]:
    payload = Command(resume=resume) if resume is not None else start
    with graph_session(services) as graph:
        graph.invoke(payload, project_config(project_id))
        snapshot = graph.get_state(project_config(project_id))
        return dict(snapshot.values or {}), pending_interrupt(snapshot)


# --------------------------------------------------------------- helpers
def layout_preview(layout: dict, width: int = 420) -> bytes:
    """Draw a wireframe of one page layout for the approval screen."""
    height = int(width * 1.414)
    image = Image.new("RGB", (width, height), (252, 250, 246))
    draw = ImageDraw.Draw(image)
    margin = int(width * 0.045)
    content_w = width - 2 * margin
    content_h = height - 2 * margin
    for panel in layout.get("panels", []):
        box = (
            margin + int(panel["x"] * content_w),
            margin + int(panel["y"] * content_h),
            margin + int((panel["x"] + panel["w"]) * content_w),
            margin + int((panel["y"] + panel["h"]) * content_h),
        )
        draw.rectangle(box, fill=(226, 230, 220), outline=(30, 30, 30), width=2)
        draw.text((box[0] + 6, box[1] + 6), panel["panel_id"], fill=(40, 40, 40))
    draw.text(
        (width // 2, height - margin // 2),
        str(layout.get("page_number", "")),
        fill=(90, 90, 90),
    )
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def palette_chips(colours: list[str]) -> str:
    chips = "".join(
        f"<span style='display:inline-block;width:20px;height:20px;background:{colour};"
        f"border:1px solid #888;border-radius:3px;margin-right:4px'></span>"
        for colour in colours[:12]
    )
    return chips


def stage_header(project: Any, values: dict) -> None:
    stage = values.get("stage") or project.stage
    st.progress(
        PROGRESS.get(stage, 0.0),
        text=f"{STAGE_LABEL.get(stage, stage)}  ·  {project.id}  ·  {project.title}",
    )
    if values.get("error"):
        st.error(values["error"])


def demo_banner(settings: Settings) -> None:
    if settings.is_demo:
        st.warning(
            "**Offline demo.** Agent answers are scripted and artwork is a "
            "placeholder; nothing is sent to a paid API. Set a key in `.env` "
            "and `COMIC_FACTORY_MODE=live` for real generation.",
            icon="🧪",
        )


# ------------------------------------------------------------------ sidebar
def sidebar(services: Services) -> str | None:
    settings = services.settings
    with st.sidebar:
        st.header("Comic Factory")
        st.caption(f"Mode: **{settings.mode}** · LLM: `{settings.provider}`")
        if settings.llm_available:
            st.caption(f"Text model: `{settings.llm_model}`")
        else:
            st.caption("Text model: scripted demo responder")
        st.caption(f"Images: `{services.image_backend.name}`")
        st.divider()

        projects = services.store.list_projects()
        if st.button("+ New project", width="stretch"):
            st.session_state.project_id = None
            st.rerun()

        current = st.session_state.get("project_id")
        if not projects:
            st.caption("No projects yet.")
        for project in projects:
            marker = "▶ " if project.id == current else ""
            label = (
                f"{marker}{project.id} · {project.title}\n"
                f"{STAGE_LABEL.get(project.stage, project.stage)}"
            )
            if st.button(label, key=f"open-{project.id}", width="stretch"):
                st.session_state.project_id = project.id
                st.rerun()

        st.divider()
        st.caption(f"Projects folder: `{settings.projects_dir}`")
        st.caption(f"Checkpoints: `{settings.db_path.name}`")
        st.caption(f"Revision limit per checkpoint: {settings.max_revisions}")
    return st.session_state.get("project_id")


# ------------------------------------------------------------- new project
def new_project(services: Services) -> None:
    st.subheader("New comic")
    st.caption(
        f"Try the bundled example at `{DEMO_STORY_PATH}` or paste any story."
    )
    with st.form("new_project"):
        title = st.text_input("Title (optional)", placeholder="Little Red Riding Hood")
        upload = st.file_uploader(
            "Original story (TXT, Markdown, DOCX or PDF)", type=["txt", "md", "docx", "pdf"]
        )
        text = st.text_area(
            "…or paste the story",
            height=220,
            placeholder="Once upon a time…",
        )
        brief = st.text_area(
            "Creative brief (optional)",
            height=100,
            placeholder="Keep the original ending. Suitable for children aged 8–12.",
        )
        references = st.file_uploader(
            "Visual references (optional, multiple)",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
        )

        with st.expander("Comic configuration", expanded=False):
            language = st.selectbox(
                "Output language",
                list(LANGUAGES),
                format_func=lambda code: LANGUAGES[code],
                index=0,
            )
            orientation = st.radio(
                "Page orientation", ["portrait", "landscape"], horizontal=True
            )
            pages = st.slider("Approximate length (pages)", 1, 20, 6)
            audience = st.text_input("Audience", value="general readers")
            panel_density = st.select_slider(
                "Panel density", ["sparse", "balanced", "dense"], value="balanced"
            )
            dialogue_density = st.select_slider(
                "Dialogue density", ["low", "medium", "high"], value="medium"
            )

        submitted = st.form_submit_button("Create and analyse", type="primary")

    if not submitted:
        return

    with tempfile.TemporaryDirectory(prefix="comic-factory-") as temp:
        story_text = text.strip()
        derived_title = title.strip()
        if upload is not None:
            upload_path = Path(temp) / upload.name
            upload_path.write_bytes(upload.getbuffer())
            try:
                file_text, file_title = read_document(upload_path)
            except InputError as exc:
                st.error(str(exc))
                return
            if not story_text:
                story_text = file_text
            derived_title = derived_title or file_title

        if not story_text:
            st.error("Provide the original story as a file or as text.")
            return
        derived_title = derived_title or story_text.strip().splitlines()[0][:80]

        reference_paths: list[Path] = []
        for index, reference in enumerate(references or [], start=1):
            suffix = Path(reference.name).suffix or ".png"
            path = Path(temp) / f"reference-{index}{suffix}"
            path.write_bytes(reference.getbuffer())
            reference_paths.append(path)

        configuration = ComicConfiguration(
            language=language,
            orientation=orientation,
            target_pages=pages,
            audience=audience.strip() or "general readers",
            panel_density=panel_density,
            dialogue_density=dialogue_density,
        )
        try:
            project = services.store.create_project(
                title=derived_title,
                text=story_text,
                brief=brief.strip(),
                reference_files=reference_paths,
                configuration=configuration,
            )
        except StoreError as exc:
            st.error(str(exc))
            return

        with st.spinner("Analysing the story and preparing the creative direction…"):
            state = initial_state(
                project_id=project.id,
                source_title=project.title,
                brief=brief.strip(),
                configuration=configuration.model_dump(mode="json"),
                reference_paths=project.source.reference_paths,
            )
            values, _ = advance(services, project.id, start=state)
        if values.get("error"):
            st.error(values["error"])
            return
        st.session_state.project_id = project.id
        st.rerun()


# --------------------------------------------------------------- checkpoints
def approval_buttons(
    key: str, *, approve_label: str = "Approve", revise_label: str = "Request changes"
) -> dict | None:
    feedback = st.text_area(
        "Notes for the revision (required to request changes)",
        key=f"{key}-feedback",
        height=90,
    )
    left, right = st.columns(2)
    if left.button(approve_label, type="primary", key=f"{key}-approve", width="stretch"):
        return {"action": "approve", "feedback": feedback.strip()}
    if right.button(revise_label, key=f"{key}-revise", width="stretch"):
        if not feedback.strip():
            st.warning("Describe the change you want before requesting a revision.")
            return None
        return {"action": "revise", "feedback": feedback.strip()}
    return None


def creative_view(payload: dict, project_id: str) -> dict | None:
    st.header("Checkpoint 1 — Creative approval")
    st.subheader(payload.get("title", ""))
    st.write(payload.get("summary", ""))

    if payload.get("interpretations"):
        with st.expander("Interpretation notes (kept separate from source facts)"):
            for note in payload["interpretations"]:
                st.write(f"- {note}")

    st.markdown("### Characters")
    st.table(
        [
            {
                "id": character["id"],
                "name": character["name"],
                "role": character["role"],
                "description": character["description"],
            }
            for character in payload.get("characters", [])
        ]
    )

    direction = payload.get("direction", {})
    st.markdown("### Creative direction")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**Concept**\n\n{direction.get('concept', '')}")
        st.markdown(f"**Adaptation strategy**\n\n{direction.get('adaptation_strategy', '')}")
        st.markdown(f"**Tone**\n\n{direction.get('tone', '')}")
        st.markdown(f"**Audience**\n\n{direction.get('intended_audience', '')}")
    with col2:
        st.markdown(f"**Artistic direction**\n\n{direction.get('artistic_direction', '')}")
        st.markdown(f"**Ending treatment**\n\n{direction.get('ending_treatment', '')}")
        if direction.get("brief_constraints"):
            st.markdown("**Brief constraints honoured**")
            for item in direction["brief_constraints"]:
                st.write(f"- {item}")
    if direction.get("acceptable_changes"):
        st.markdown("**Allowed changes**")
        for item in direction["acceptable_changes"]:
            st.write(f"- {item}")
    if direction.get("storytelling_principles"):
        st.markdown("**Storytelling principles**")
        for item in direction["storytelling_principles"]:
            st.write(f"- {item}")

    style = payload.get("style", {})
    with st.expander("Style specification", expanded=True):
        st.markdown(
            f"**Medium:** {style.get('medium') or '—'}  \n"
            f"**Rendering:** {style.get('rendering') or '—'}  \n"
            f"**Linework:** {style.get('linework') or '—'}  \n"
            f"**Lighting:** {style.get('lighting') or '—'}  \n"
            f"**Mood:** {style.get('mood') or '—'}  \n"
            f"**Analysis:** `{style.get('analysis_method')}`"
        )
        if style.get("palette"):
            st.markdown(palette_chips(style["palette"]), unsafe_allow_html=True)
        for reference in style.get("references", []):
            st.caption(
                f"{reference['filename']} — role: {reference['role']} · "
                f"use: {reference['use']} · confidence {reference['confidence']:.2f}"
            )
    images = [path for path in payload.get("reference_images", []) if Path(path).exists()]
    if images:
        st.markdown("### Uploaded references")
        columns = st.columns(min(4, len(images)))
        for column, path in zip(columns, images):
            column.image(path, width="stretch")

    st.caption(
        f"Revision {payload.get('revision', 0)} of at most "
        f"{payload.get('max_revisions', 0)}"
    )
    return approval_buttons(f"creative-{project_id}-{payload.get('revision', 0)}")


def storyboard_view(payload: dict, project_id: str) -> dict | None:
    st.header("Checkpoint 2 — Storyboard & layout approval")
    fallback_pages = [
        layout["page_number"]
        for layout in payload.get("layouts", [])
        if layout.get("source") == "fallback"
    ]
    if fallback_pages:
        st.info(
            "The layout designer did not return a valid layout and deterministic "
            f"templates were used for page(s) {fallback_pages}. You can request "
            "changes or approve them as-is."
        )

    st.markdown(f"**Pages:** {payload.get('page_count', 0)} · "
                f"**Panels:** {len(payload.get('panels', []))}")
    st.table(
        [
            {
                "id": scene["id"],
                "index": scene["index"],
                "title": scene["title"],
                "summary": scene["summary"],
            }
            for scene in payload.get("scenes", [])
        ]
    )

    st.markdown("### Panels and dialogue")
    for panel in payload.get("panels", []):
        title = f"{panel['id']} · {panel['beat']} · {panel['scene']}"
        with st.expander(title):
            st.write(panel["description"])
            st.caption("Characters: " + ", ".join(panel.get("characters", [])))
            if panel.get("lines"):
                for line in panel["lines"]:
                    speaker = line.get("speaker") or "—"
                    st.markdown(f"**{line['kind']} · {speaker}:** {line['text']}")
            else:
                st.caption("No words on this panel.")

    st.markdown("### Page layouts")
    layouts = payload.get("layouts", [])
    for start in range(0, len(layouts), 3):
        columns = st.columns(3)
        for column, layout in zip(columns, layouts[start : start + 3]):
            column.image(
                layout_preview(layout),
                caption=f"Page {layout['page_number']}",
                width="stretch",
            )

    st.caption(
        f"Revision {payload.get('revision', 0)} of at most "
        f"{payload.get('max_revisions', 0)}"
    )
    return approval_buttons(f"storyboard-{project_id}-{payload.get('revision', 0)}")


def artwork_view(payload: dict, project_id: str, revision: int) -> dict | None:
    st.header("Checkpoint 3 — Artwork approval")
    st.markdown("#### Character references")
    references = payload.get("character_references", [])
    if references:
        columns = st.columns(min(4, len(references)))
        for column, reference in zip(columns, references):
            if reference.get("path") and Path(reference["path"]).exists():
                column.image(reference["path"], caption=reference["name"], width="stretch")
            else:
                column.warning(f"{reference['name']}: reference {reference['status']}")

    st.markdown("#### Page previews")
    pages = payload.get("pages", [])
    for start in range(0, len(pages), 2):
        columns = st.columns(2)
        for column, page in zip(columns, pages[start : start + 2]):
            if page.get("path") and Path(page["path"]).exists():
                column.image(
                    page["path"],
                    caption=f"Page {page['page_number']}",
                    width="stretch",
                )
            else:
                column.warning(f"Page {page['page_number']} did not render")

    st.markdown("#### Panel illustrations")
    panels = payload.get("panels", [])
    for start in range(0, len(panels), 4):
        columns = st.columns(4)
        for column, panel in zip(columns, panels[start : start + 4]):
            with column:
                if panel.get("path") and Path(panel["path"]).exists():
                    st.image(panel["path"], caption=panel["panel_id"], width="stretch")
                else:
                    st.warning(f"{panel['panel_id']}: {panel.get('status')}")
                if panel.get("error"):
                    st.caption(panel["error"])

    failed = [
        panel["panel_id"]
        for panel in panels
        if panel.get("status") not in ("ok", "skipped", "dry")
    ]
    selection = st.multiselect(
        "Panels to regenerate (only these are sent to the image API)",
        options=[panel["panel_id"] for panel in panels],
        default=failed,
        key=f"regen-{project_id}-{revision}",
    )
    feedback = st.text_area(
        "Adjustment note for the selected panels (optional)",
        key=f"art-feedback-{project_id}-{revision}",
        height=80,
        placeholder="e.g. The wolf looks too friendly; make the forest darker.",
    )

    left, middle, right = st.columns(3)
    if left.button("Approve artwork", type="primary", width="stretch", key="art-approve"):
        return {"action": "approve", "feedback": feedback.strip()}
    if middle.button("Regenerate selected", width="stretch", key="art-regen"):
        if not selection:
            st.warning("Select at least one panel to regenerate.")
            return None
        return {
            "action": "regenerate",
            "panels": selection,
            "feedback": feedback.strip(),
        }
    if right.button("Cancel project", width="stretch", key="art-cancel"):
        return {"action": "cancel"}
    st.caption(
        f"Revision {payload.get('revision', 0)} of at most "
        f"{payload.get('max_revisions', 0)}"
    )
    return None


def complete_view(services: Services, project: Any, values: dict) -> None:
    st.header("Complete")
    st.success(f"“{project.title}” is finished.")
    store = services.store
    pdf_relative = values.get("pdf_path")
    if not pdf_relative and store.pdf_path(project.id).exists():
        pdf_relative = "output/comic.pdf"
    if pdf_relative:
        pdf_path = store.path(project.id, pdf_relative)
        if pdf_path.exists():
            st.download_button(
                "Download PDF",
                data=pdf_path.read_bytes(),
                file_name=f"{project.id}-comic.pdf",
                mime="application/pdf",
                type="primary",
            )

    quality_model = store.load_artifact(
        project.id, "layout", "quality_report", QualityReport
    )
    quality = (
        quality_model.model_dump(mode="json")
        if quality_model
        else (values.get("quality_report") or {})
    )
    if quality:
        st.markdown("### Quality report")
        st.write(f"Overall: **{quality.get('overall', 'unknown')}**")
        st.table(
            [
                {
                    "check": check["name"],
                    "status": check["status"],
                    "detail": check["detail"],
                }
                for check in quality.get("checks", [])
            ]
        )
        if quality.get("rework"):
            st.markdown("### Suggested rework (nothing was regenerated automatically)")
            for item in quality["rework"]:
                st.write(
                    f"- **{item['kind']}** `{item['target_id']}` — {item['reason']} "
                    f"→ _{item['minimal_action']}_"
                )

    pages_model = store.load_artifact(project.id, "layout", "pages", PageBundle)
    pages = (
        [page.model_dump(mode="json") for page in pages_model.pages]
        if pages_model
        else values.get("pages", [])
    )
    if pages:
        st.markdown("### Pages")
        for start in range(0, len(pages), 3):
            columns = st.columns(3)
            for column, page in zip(columns, pages[start : start + 3]):
                if page.get("rendered_path"):
                    path = store.path(project.id, page["rendered_path"])
                    if path.exists():
                        column.image(
                            path,
                            caption=f"Page {page['page_number']}",
                            width="stretch",
                        )

    script = store.load_artifact(
        project.id, "storyboard", "comic_script", ComicScript
    )
    if script is not None:
        lines = {
            line.id: (block.panel_id, line.kind, line.text)
            for block in script.panels
            for line in block.lines
        }
        with st.expander("Edit a dialogue line (illustrations are kept)"):
            if not lines:
                st.caption("This comic has no words.")
            else:
                line_id = st.selectbox(
                    "Line",
                    list(lines),
                    format_func=lambda value: (
                        f"{lines[value][0]} · {value} · {lines[value][2][:60]}"
                    ),
                    key=f"edit-select-{project.id}",
                )
                new_text = st.text_input(
                    "New text",
                    value=lines[line_id][2],
                    key=f"edit-text-{project.id}-{line_id}",
                )
                st.caption(
                    "Only lettering and the PDF are rebuilt. Every panel "
                    "illustration stays exactly as approved."
                )
                if st.button("Apply edit", key=f"edit-apply-{project.id}"):
                    try:
                        update_dialogue(
                            services,
                            project.id,
                            line_id=line_id,
                            text=new_text,
                            panel_id=lines[line_id][0],
                        )
                    except EditError as exc:
                        st.error(str(exc))
                    else:
                        st.success("Re-lettered and re-exported.")
                        st.rerun()

    store_manifest = store.load_manifest(project.id)
    with st.expander("Project manifest"):
        st.json(
            {
                "stage": store_manifest.stage,
                "artifact_versions": store_manifest.artifact_versions,
                "models": store_manifest.models,
                "approvals": [
                    approval.model_dump(mode="json")
                    for approval in store_manifest.approvals
                ],
                "outstanding_errors": store_manifest.outstanding_errors,
            }
        )


def blocked_view(services: Services, project: Any, values: dict) -> None:
    st.header("Workflow stopped")
    st.error(values.get("error") or project.last_error or "The workflow is blocked.")
    st.caption(
        "Start a new project, or open a different one. Nothing was silently "
        "approved."
    )


# --------------------------------------------------------------------- main
def main() -> None:
    st.set_page_config(page_title="Comic Factory", page_icon="🗞️", layout="wide")
    settings = _settings()
    services = services_or_stop()
    demo_banner(settings)

    project_id = sidebar(services)
    if not project_id:
        new_project(services)
        return

    store: ProjectStore = services.store
    try:
        project = store.load_project(project_id)
    except StoreError as exc:
        st.error(str(exc))
        return

    values, payload = read_state(services, project_id)
    stage_header(project, values)

    if not values and project.stage == "created":
        st.info("This project has not started yet.")
        if st.button("Start production", type="primary"):
            state = initial_state(
                project_id=project.id,
                source_title=project.title,
                brief=project.source.brief,
                configuration=project.configuration.model_dump(mode="json"),
                reference_paths=project.source.reference_paths,
            )
            advance(services, project.id, start=state)
            st.rerun()
        return

    if values.get("stage") == "failed" or project.stage == "failed":
        st.error(values.get("error") or project.last_error or "The workflow failed.")
        manifest = store.load_manifest(project.id)
        if manifest.outstanding_errors:
            st.caption("Outstanding errors: " + " | ".join(manifest.outstanding_errors))
        return
    if values.get("stage") == "blocked" or project.stage == "blocked":
        blocked_view(services, project, values)
        return
    if values.get("stage") == "complete" or project.stage == "complete":
        complete_view(services, project, values)
        return

    if payload is None:
        st.info(
            "No approval is waiting. The last run may have been interrupted "
            "between nodes."
        )
        if st.button("Continue from the last checkpoint", type="primary"):
            with st.spinner("Continuing the workflow…"):
                advance(services, project_id)
            st.rerun()
        return

    checkpoint = payload.get("checkpoint")
    if checkpoint == "creative":
        decision = creative_view(payload, project_id)
    elif checkpoint == "storyboard":
        decision = storyboard_view(payload, project_id)
    elif checkpoint == "artwork":
        decision = artwork_view(
            payload, project_id, int(payload.get("revision", 0))
        )
    else:
        st.warning(f"Unknown checkpoint: {checkpoint}")
        return

    if decision is not None:
        with st.spinner("Running the next production stage…"):
            advance(services, project_id, resume=decision)
        st.rerun()


if __name__ == "__main__":
    main()
