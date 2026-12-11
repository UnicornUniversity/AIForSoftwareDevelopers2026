"""Streamlit front end for Comic Factory.

The UI renders the graph's state and the checkpoint payloads; it never decides
story content. Approvals are the only thing it sends back, as
``Command(resume=...)`` values, so the four checkpoints stay mandatory.

Run from this folder:

    .venv\\Scripts\\streamlit.exe run app.py
"""

from __future__ import annotations

import io
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterator

import streamlit as st
from langgraph.types import Command
from PIL import Image, ImageDraw

from comic_factory.agents import StoryboardSketch
from comic_factory.config import PROJECT_ROOT, Settings, load_settings
from comic_factory.demo import DEMO_STORY_PATH
from comic_factory.graph.checkpoints import sqlite_checkpointer
from comic_factory.graph.state import initial_state
from comic_factory.graph.workflow import build_workflow, pending_interrupt, project_config
from comic_factory.editing import reletter_project, update_dialogue
from comic_factory.inputs import SUPPORTED_SUFFIXES, InputError, read_document
from comic_factory.progress import ProgressReporter
from comic_factory.schemas import (
    ComicConfiguration,
    ComicScript,
    PageBundle,
    QualityReport,
    StoryboardPreviewBundle,
    StyleSource,
)
from comic_factory.services import Services, build_services
from comic_factory.storage import ProjectStore, StoreError
from comic_factory.styles import (
    artifact_name,
    encode_asset,
    encode_panel,
    style_key,
    style_name,
    unique_keys,
)

STAGE_LABEL = {
    "created": "Created",
    "input_analysis": "Analysing inputs",
    "creative_approval": "Checkpoint 1 — Creative approval",
    "story_production": "Producing storyboard and layout",
    "storyboard_approval": "Checkpoint 2 — Storyboard & layout approval",
    "asset_production": "Generating characters & backgrounds",
    "asset_approval": "Checkpoint 3 — Characters & backgrounds approval",
    "image_production": "Generating artwork",
    "artwork_approval": "Checkpoint 4 — Artwork approval",
    "assembly": "Assembling pages",
    "complete": "Complete",
    "failed": "Failed",
    "blocked": "Blocked",
}

PROGRESS = {
    "created": 0.02,
    "input_analysis": 0.1,
    "creative_approval": 0.18,
    "story_production": 0.32,
    "storyboard_approval": 0.42,
    "asset_production": 0.55,
    "asset_approval": 0.62,
    "image_production": 0.75,
    "artwork_approval": 0.85,
    "assembly": 0.94,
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

BUNDLED_STORY_DIR = PROJECT_ROOT / "data" / "demo"
BUNDLED_STYLE_DIR = PROJECT_ROOT / "data" / "styles"
DEFAULT_STYLE_PATH = BUNDLED_STYLE_DIR / "classic-fantasy-dnd.md"
STYLE_SUFFIXES = {".md", ".markdown", ".txt"}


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
            "Copy .env.example to .env and add a key, or set "
            "COMIC_FACTORY_MODE=demo to explore the workflow offline."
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
    progress: ProgressReporter | None = None,
) -> tuple[dict, Any | None]:
    if progress is not None:
        services = replace(services, progress=progress)
    payload = Command(resume=resume) if resume is not None else start
    with graph_session(services) as graph:
        graph.invoke(payload, project_config(project_id))
        snapshot = graph.get_state(project_config(project_id))
        return dict(snapshot.values or {}), pending_interrupt(snapshot)


class StreamlitProgress:
    """Paint a Streamlit progress bar from a running graph node."""

    def __init__(self, bar: Any):
        self.bar = bar

    def update(
        self, stage: str, current: int, total: int, message: str = ""
    ) -> None:
        fraction = (current / total) if total else 0.0
        label = STAGE_LABEL.get(stage, stage)
        detail = f" · {message}" if message else ""
        suffix = f" ({current}/{total})" if total else ""
        self.bar.progress(
            min(max(fraction, 0.0), 1.0),
            text=f"{label}{detail}{suffix}",
        )


def run_pending_action(services: Services) -> None:
    """Run the action a button queued, on a page with no action buttons.

    Streamlit reruns synchronously, so a long node would otherwise leave the
    previous page's red primary buttons clickable and queue a second run. The
    click only records the action and reruns; this page renders first, then
    performs the work, so there is nothing to click while it runs.
    """
    action = st.session_state.pop("pending-action", None)
    if not action:
        st.rerun()
        return
    project_id = action.get("project_id") or st.session_state.get("project_id")
    st.header("Working…")
    st.info(
        "The workflow is running. Action buttons are locked until this step "
        "finishes."
    )
    if not project_id:
        st.error("No project is selected.")
        return
    bar = st.progress(0.0, text="Starting…")
    try:
        kind = action.get("kind")
        if kind == "start":
            advance(
                services,
                project_id,
                start=action.get("state"),
                progress=StreamlitProgress(bar),
            )
        elif kind == "resume":
            advance(
                services,
                project_id,
                resume=action.get("decision"),
                progress=StreamlitProgress(bar),
            )
        elif kind == "reletter":
            bar.progress(0.4, text="Re-lettering pages…")
            pdfs = reletter_project(
                services,
                project_id,
                note=action.get("note")
                or "Pages re-lettered from the current script and layout.",
            )
            bar.progress(1.0, text=f"Re-lettered {len(pdfs)} style(s).")
        elif kind == "edit":
            bar.progress(0.4, text="Applying the dialogue edit…")
            pdfs = update_dialogue(
                services,
                project_id,
                line_id=str(action["line_id"]),
                text=str(action["text"]),
                panel_id=action.get("panel_id"),
            )
            bar.progress(
                1.0, text=f"Re-lettered and re-exported {len(pdfs)} style(s)."
            )
        else:
            st.error(f"Unknown action: {kind}")
            return
    except Exception as exc:
        st.error(f"{type(exc).__name__}: {exc}")
        if st.button("Back to project", type="primary"):
            st.rerun()
        return
    st.rerun()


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


def with_mockups(services: Services, project_id: str, payload: dict) -> dict:
    """Backfill mockups for projects that reached a gate before they existed."""
    if payload.get("styles") or payload.get("sketch_pages"):
        return payload
    try:
        bundle = services.store.load_artifact(
            project_id, "layout", "storyboard_previews", StoryboardPreviewBundle
        )
        if bundle is None or not bundle.pages:
            project = services.store.load_project(project_id)
            bundle = StoryboardSketch.from_store(
                services.store,
                project_id,
                language=project.configuration.language,
                dpi=services.settings.page_dpi,
            )
            if bundle is None or not bundle.pages:
                return payload
            services.store.save_artifact(
                project_id, "layout", "storyboard_previews", bundle
            )
    except Exception:
        return payload

    project_dir = services.store.project_dir(project_id)
    sketches = {
        item.panel_id: str(project_dir / item.path) for item in bundle.panels
    }
    enriched = dict(payload)
    enriched["sketch_pages"] = [
        {
            "page_number": item.page_number,
            "path": str(project_dir / item.path),
            "panel_ids": item.panel_ids,
        }
        for item in bundle.pages
    ]
    enriched["panels"] = [
        {
            **panel,
            "sketch": panel.get("sketch")
            or sketches.get(panel.get("panel_id") or panel.get("id") or ""),
        }
        for panel in payload.get("panels", [])
    ]
    return enriched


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
        st.caption(
            f"Change-request limit per checkpoint: {settings.max_revisions}"
        )
    return st.session_state.get("project_id")


# ------------------------------------------------------------- new project
def bundled_documents(
    directory: Path,
    suffixes: set[str],
    *,
    exclude: set[str] = frozenset(),
) -> list[Path]:
    """List the bundled example documents shown in the new-project form."""
    if not directory.is_dir():
        return []
    return sorted(
        (
            path
            for path in directory.iterdir()
            if path.is_file()
            and path.suffix.lower() in suffixes
            and path.name.lower() not in exclude
        ),
        key=lambda path: path.name.lower(),
    )


def document_label(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def save_upload(upload: Any, directory: Path) -> Path:
    path = directory / upload.name
    path.write_bytes(upload.getbuffer())
    return path


def new_project(services: Services) -> None:
    st.subheader("New comic")
    create_error = st.session_state.pop("create-error", None)
    if create_error:
        st.error(create_error)
    st.caption(
        "Pick a bundled story and one or more visual styles, or upload your own. "
        "The story, storyboard, script and layout are shared; every selected "
        "style becomes its own illustrated comic and PDF."
    )

    story_files = bundled_documents(BUNDLED_STORY_DIR, SUPPORTED_SUFFIXES)
    story_index = (
        story_files.index(DEMO_STORY_PATH) if DEMO_STORY_PATH in story_files else 0
    )
    style_files = bundled_documents(
        BUNDLED_STYLE_DIR, STYLE_SUFFIXES, exclude={"readme.md"}
    )
    creating = bool(st.session_state.get("creating-project"))

    with st.form("new_project"):
        title = st.text_input("Title (optional)", placeholder="Little Red Riding Hood")
        story_choice = st.selectbox(
            "Original story",
            story_files,
            index=story_index if story_files else None,
            format_func=document_label,
        )
        story_upload = st.file_uploader(
            "…or upload a different story (TXT, Markdown, DOCX or PDF)",
            type=["txt", "md", "docx", "pdf"],
        )
        brief = st.text_area(
            "Creative brief (optional)",
            height=100,
            placeholder="Keep the original ending. Suitable for children aged 8–12.",
        )
        style_choices = st.multiselect(
            "Visual styles (one comic per selected style)",
            style_files,
            default=style_files,
            format_func=document_label,
            help=(
                "The checklist reads every guide in data/styles. All are "
                "selected by default. The same approved story is illustrated "
                "once per style."
            ),
        )
        style_upload = st.file_uploader(
            "…or upload an extra style guide (.md, .txt, .docx or .pdf)",
            type=["md", "txt", "docx", "pdf"],
        )
        st.caption(
            "Bundled styles: `data/styles/classic-fantasy-dnd.md` and "
            "`data/styles/blade-runner.md`. A longer reference is "
            "`week10/black-tower/art/GAME_ART_STYLE.md`."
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

        submitted = st.form_submit_button(
            "Create and analyse", type="primary", disabled=creating
        )

    if submitted and not creating:
        # Rerun once with the button disabled, then do the slow work on that
        # run so the form cannot be submitted a second time.
        st.session_state["creating-project"] = True
        st.rerun()

    if not creating:
        return

    error: str | None = None
    project = None
    try:
        with tempfile.TemporaryDirectory(prefix="comic-factory-") as temp:
            story_path = (
                save_upload(story_upload, Path(temp))
                if story_upload is not None
                else story_choice
            )
            if story_path is None:
                raise InputError("Provide the original story as a file.")
            story_text, file_title = read_document(story_path)
            derived_title = title.strip() or file_title

            style_sources: list[StyleSource] = []
            for path in style_choices:
                description, _ = read_document(path)
                style_sources.append(
                    StyleSource(
                        key=style_key(path.stem),
                        name=style_name(path),
                        description=description,
                        source_path=document_label(path),
                    )
                )
            if style_upload is not None:
                uploaded_path = save_upload(style_upload, Path(temp))
                description, _ = read_document(uploaded_path)
                style_sources.append(
                    StyleSource(
                        key=style_key(uploaded_path.stem),
                        name=style_name(uploaded_path),
                        description=description,
                        source_path=uploaded_path.name,
                    )
                )
            style_sources = unique_keys(style_sources)
            if not style_sources:
                raise InputError(
                    "Select at least one visual style, or upload a style guide."
                )

            configuration = ComicConfiguration(
                language=language,
                orientation=orientation,
                target_pages=pages,
                audience=audience.strip() or "general readers",
                panel_density=panel_density,
                dialogue_density=dialogue_density,
            )
            project = services.store.create_project(
                title=derived_title,
                text=story_text,
                brief=brief.strip(),
                style_description=style_sources[0].description,
                style_sources=style_sources,
                configuration=configuration,
            )

            state = initial_state(
                project_id=project.id,
                source_title=project.title,
                brief=brief.strip(),
                configuration=configuration.model_dump(mode="json"),
                style_description=project.source.style_description,
                style_sources=[
                    source.model_dump(mode="json") for source in style_sources
                ],
            )
            st.session_state["pending-action"] = {
                "kind": "start",
                "project_id": project.id,
                "state": state,
            }
    except (InputError, StoreError) as exc:
        error = str(exc)
    finally:
        st.session_state["creating-project"] = False

    if error is not None:
        st.session_state["create-error"] = error
    elif project is not None:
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

    def style_block(style: dict) -> None:
        if style.get("style_description"):
            st.markdown("**Your style description**")
            st.write(style["style_description"])
        else:
            st.caption(
                "No style description was supplied. The Creative Direction above "
                "proposes the look."
            )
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
        if style.get("composition_rules"):
            st.markdown("**Composition rules**")
            for rule in style["composition_rules"]:
                st.write(f"- {rule}")
        if style.get("avoid"):
            st.markdown("**Avoid**")
            for item in style["avoid"]:
                st.write(f"- {item}")
        if style.get("notes"):
            st.caption(style["notes"])

    styles = payload.get("styles") or []
    st.markdown("### Visual styles")
    st.caption(
        "The base story and creative direction are shared. Each selected style "
        "below becomes a separate illustrated comic after the base is approved."
    )
    if styles:
        tabs = st.tabs([item.get("name", item.get("key", "Style")) for item in styles])
        for tab, item in zip(tabs, styles):
            with tab:
                style_block(item.get("style") or {})
    else:
        style_block(payload.get("style") or {})

    st.caption(
        f"Changes requested so far: {payload.get('revision', 0)} · "
        f"limit {payload.get('max_revisions', 0)}. "
        "Approving does not use a revision."
    )
    return approval_buttons(f"creative-{project_id}-{payload.get('revision', 0)}")


def storyboard_view(
    payload: dict,
    project_id: str,
    *,
    services: Services,
    demo: bool = False,
) -> dict | None:
    payload = with_mockups(services, project_id, payload)
    st.header("Checkpoint 2 — Storyboard & layout approval")
    fallback_pages = [
        layout["page_number"]
        for layout in payload.get("layouts", [])
        if layout.get("source") == "fallback"
    ]
    if fallback_pages:
        if demo:
            st.info(
                "Demo mode uses deterministic layout templates for page(s) "
                f"{fallback_pages}; the scripted responder does not design a "
                "layout. Approve them to continue."
            )
        else:
            st.info(
                "The layout designer did not return a valid layout and deterministic "
                f"templates were used for page(s) {fallback_pages}. You can request "
                "changes or approve them as-is."
            )

    st.info(
        "These mockups are drawn before any image API call. Labelled shapes are "
        "characters at the positions the Visual Director chose; bubbles contain "
        "the real script and their tails point at the speaker."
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

    st.markdown("### Page mockups")

    def mockup_pages(pages: list[dict]) -> None:
        if not pages:
            return
        tabs = st.tabs([f"Page {page['page_number']}" for page in pages])
        for tab, page in zip(tabs, pages):
            with tab:
                path = page.get("path")
                if path and Path(path).exists():
                    tab.image(
                        path,
                        caption=(
                            f"Page {page['page_number']} mockup — character "
                            "positions and dialogue before artwork"
                        ),
                        width="stretch",
                    )
                else:
                    tab.warning(
                        f"Mockup for page {page['page_number']} is missing."
                    )

    styles = payload.get("styles") or []
    rendered_any = False
    if styles:
        for item in styles:
            pages = item.get("sketch_pages") or []
            if pages:
                rendered_any = True
            st.markdown(f"#### {item.get('name', item.get('key', 'Style'))}")
            mockup_pages(pages)
    elif payload.get("sketch_pages"):
        rendered_any = True
        mockup_pages(payload["sketch_pages"])

    if not rendered_any:
        st.caption(
            "This project has no mockups yet; showing the layout geometry only. "
            "Re-run story production to get mockups."
        )
        layouts = payload.get("layouts", [])
        for start in range(0, len(layouts), 3):
            columns = st.columns(3)
            for column, layout in zip(columns, layouts[start : start + 3]):
                column.image(
                    layout_preview(layout),
                    caption=f"Page {layout['page_number']} layout",
                    width="stretch",
                )

    st.markdown("### Panels, characters and dialogue")
    for panel in payload.get("panels", []):
        title = f"{panel['id']} · {panel['beat']} · {panel['scene']}"
        with st.expander(title):
            left, right = st.columns([1, 1])
            with left:
                sketch = panel.get("sketch")
                if sketch and Path(sketch).exists():
                    st.image(
                        sketch, caption="Panel mockup", width="stretch"
                    )
                else:
                    st.caption("No panel mockup for this panel.")
            with right:
                st.write(panel["description"])
                cast = panel.get("cast") or []
                if cast:
                    st.markdown("**Characters in this panel**")
                    for member in cast:
                        details = []
                        if member.get("position"):
                            details.append(f"position: {member['position']}")
                        if member.get("expression"):
                            details.append(f"expression: {member['expression']}")
                        suffix = (
                            f" — {'; '.join(details)}" if details else ""
                        )
                        st.markdown(f"- **{member['name']}**{suffix}")
                else:
                    st.caption("No characters in this panel.")

                visual = panel.get("visual") or {}
                if visual.get("action"):
                    st.markdown(f"**Action:** {visual['action']}")
                if visual.get("background"):
                    st.markdown(f"**Background:** {visual['background']}")
                camera = " · ".join(
                    part
                    for part in (
                        visual.get("camera_distance"),
                        visual.get("camera_angle"),
                    )
                    if part
                )
                if camera:
                    st.caption(f"Camera: {camera}")

                st.markdown("**Dialogue**")
                if panel.get("lines"):
                    for line in panel["lines"]:
                        speaker = line.get("speaker") or "—"
                        st.markdown(
                            f"**{line['kind']} · {speaker}:** {line['text']}"
                        )
                else:
                    st.caption("No words on this panel.")

    st.caption(
        f"Changes requested so far: {payload.get('revision', 0)} · "
        f"limit {payload.get('max_revisions', 0)}. "
        "Approving does not use a revision."
    )
    return approval_buttons(f"storyboard-{project_id}-{payload.get('revision', 0)}")


def assets_view(
    payload: dict, project_id: str, revision: int, *, services: Services
) -> dict | None:
    st.header("Checkpoint 3 — Characters & backgrounds")
    st.info(
        "These are the real character portraits and location plates. Once "
        "approved they anchor every panel illustration for their style."
    )
    styles = payload.get("styles") or []
    options: list[str] = []
    labels: dict[str, str] = {}
    failed: list[str] = []
    for item in styles:
        key = item.get("key", "")
        name = item.get("name", key)
        with st.expander(name, expanded=True):
            st.markdown("**Characters**")
            characters = item.get("characters") or []
            if characters:
                columns = st.columns(min(4, len(characters)))
                for column, character in zip(columns, characters):
                    if character.get("path") and Path(character["path"]).exists():
                        column.image(
                            character["path"],
                            caption=character["name"],
                            width="stretch",
                        )
                    else:
                        column.warning(
                            f"{character['name']}: {character.get('status')}"
                        )
                for character in characters:
                    option = encode_asset(key, "character", character["id"])
                    options.append(option)
                    labels[option] = f"{name} · character · {character['name']}"
                    if character.get("status") not in ("ok", "skipped", "dry"):
                        failed.append(option)
            else:
                st.caption("No character references for this style.")

            st.markdown("**Backgrounds**")
            backgrounds = item.get("backgrounds") or []
            if backgrounds:
                columns = st.columns(min(3, len(backgrounds)))
                for column, background in zip(columns, backgrounds):
                    if background.get("path") and Path(background["path"]).exists():
                        column.image(
                            background["path"],
                            caption=background["name"],
                            width="stretch",
                        )
                    else:
                        column.warning(
                            f"{background['name']}: {background.get('status')}"
                        )
                for background in backgrounds:
                    option = encode_asset(key, "background", background["id"])
                    options.append(option)
                    labels[option] = f"{name} · background · {background['name']}"
                    if background.get("status") not in ("ok", "skipped", "dry"):
                        failed.append(option)
            else:
                st.caption("No background plates for this style.")

    selection = st.multiselect(
        "Assets to regenerate (only these are sent to the image API)",
        options=options,
        default=failed,
        format_func=lambda value: labels.get(value, value),
        key=f"asset-regen-{project_id}-{revision}",
    )
    feedback = st.text_area(
        "Adjustment note for the selected assets (optional)",
        key=f"asset-feedback-{project_id}-{revision}",
        height=80,
        placeholder="e.g. The wolf should look older; make the forest colder.",
    )

    left, middle, right = st.columns(3)
    if left.button(
        "Approve characters & backgrounds",
        type="primary",
        width="stretch",
        key="asset-approve",
    ):
        return {"action": "approve", "feedback": feedback.strip()}
    if middle.button("Regenerate selected", width="stretch", key="asset-regen"):
        if not selection:
            st.warning("Select at least one character or background to regenerate.")
            return None
        return {
            "action": "regenerate",
            "assets": selection,
            "feedback": feedback.strip(),
        }
    if right.button("Cancel project", width="stretch", key="asset-cancel"):
        return {"action": "cancel"}
    st.caption(
        f"Changes requested so far: {payload.get('revision', 0)} · "
        f"limit {payload.get('max_revisions', 0)}. "
        "Approving does not use a revision."
    )
    return None


def artwork_view(
    payload: dict, project_id: str, revision: int, *, services: Services
) -> dict | None:
    payload = with_mockups(services, project_id, payload)
    st.header("Checkpoint 4 — Artwork approval")

    def mockup_pages(pages: list[dict]) -> None:
        if not pages:
            return
        tabs = st.tabs([f"Page {page['page_number']}" for page in pages])
        for tab, page in zip(tabs, pages):
            with tab:
                path = page.get("path")
                if path and Path(path).exists():
                    tab.image(
                        path,
                        caption=(
                            f"Page {page['page_number']} mockup — "
                            "character positions and dialogue"
                        ),
                        width="stretch",
                    )
                else:
                    tab.warning(
                        f"Mockup for page {page['page_number']} is missing."
                    )

    styles = payload.get("styles")
    if not styles:
        styles = [
            {
                "key": "",
                "name": "Comic",
                "character_references": payload.get("character_references", []),
                "panels": payload.get("panels", []),
                "pages": payload.get("pages", []),
                "sketch_pages": payload.get("sketch_pages", []),
            }
        ]

    options: list[str] = []
    labels: dict[str, str] = {}
    failed: list[str] = []
    style_tabs = st.tabs([item.get("name", item.get("key", "Style")) for item in styles])
    for tab, item in zip(style_tabs, styles):
        key = item.get("key", "")
        name = item.get("name", key)
        panels = item.get("panels") or []
        with tab:
            sketch_pages = item.get("sketch_pages") or []
            wanted = [panel for panel in panels if panel.get("path")]
            if sketch_pages:
                with st.expander(
                    "Storyboard mockups (before artwork)", expanded=not wanted
                ):
                    mockup_pages(sketch_pages)

            st.markdown("#### Character references")
            references = item.get("character_references") or []
            if references:
                columns = st.columns(min(4, len(references)))
                for column, reference in zip(columns, references):
                    if reference.get("path") and Path(reference["path"]).exists():
                        column.image(
                            reference["path"],
                            caption=reference["name"],
                            width="stretch",
                        )
                    else:
                        column.warning(
                            f"{reference['name']}: reference {reference['status']}"
                        )

            st.markdown("#### Page previews")
            pages = item.get("pages") or []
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
            for start in range(0, len(panels), 4):
                columns = st.columns(4)
                for column, panel in zip(columns, panels[start : start + 4]):
                    with column:
                        if panel.get("path") and Path(panel["path"]).exists():
                            st.image(
                                panel["path"],
                                caption=panel["panel_id"],
                                width="stretch",
                            )
                        else:
                            st.warning(
                                f"{panel['panel_id']}: {panel.get('status')}"
                            )
                        if panel.get("error"):
                            st.caption(panel["error"])
                        sketch = panel.get("sketch")
                        if sketch and Path(sketch).exists():
                            with st.expander("Storyboard mockup"):
                                st.image(
                                    sketch,
                                    caption="Intended characters and dialogue",
                                    width="stretch",
                                )

        for panel in panels:
            option = encode_panel(key, panel["panel_id"]) if key else panel["panel_id"]
            options.append(option)
            labels[option] = f"{name} · {panel['panel_id']}"
            if panel.get("status") not in ("ok", "skipped", "dry"):
                failed.append(option)

    selection = st.multiselect(
        "Panels to regenerate (only these are sent to the image API)",
        options=options,
        default=failed,
        format_func=lambda value: labels.get(value, value),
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
        f"Changes requested so far: {payload.get('revision', 0)} · "
        f"limit {payload.get('max_revisions', 0)}. "
        "Approving does not use a revision."
    )
    return None


def _render_quality(quality: dict) -> None:
    if not quality:
        return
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
        st.markdown("Suggested rework (nothing was regenerated automatically)")
        for item in quality["rework"]:
            st.write(
                f"- **{item['kind']}** `{item['target_id']}` — {item['reason']} "
                f"→ _{item['minimal_action']}_"
            )


def complete_view(services: Services, project: Any, values: dict) -> None:
    st.header("Complete")
    st.success(f"“{project.title}” is finished.")
    store = services.store
    styles = project.source.effective_styles()

    pdf_paths = dict(values.get("pdf_paths") or {})
    if not pdf_paths:
        for source in styles:
            per_style = store.pdf_path(project.id, source.key)
            if per_style.exists():
                pdf_paths[source.key] = per_style.relative_to(
                    store.project_dir(project.id)
                ).as_posix()
        if not pdf_paths and store.pdf_path(project.id).exists():
            pdf_paths["comic"] = "output/comic.pdf"

    st.markdown("### Downloads")
    if not pdf_paths:
        st.warning("No PDF was found for this project.")
    for index, (key, relative) in enumerate(sorted(pdf_paths.items())):
        pdf_path = store.path(project.id, relative)
        if not pdf_path.exists():
            continue
        label = next(
            (source.name for source in styles if source.key == key),
            key,
        )
        st.download_button(
            f"Download {label} PDF",
            data=pdf_path.read_bytes(),
            file_name=f"{project.id}-{key}.pdf",
            mime="application/pdf",
            type="primary",
            key=f"download-{key}-{index}",
        )

    for source in styles:
        st.markdown(f"### {source.name}")
        quality_model = store.load_artifact(
            project.id,
            "layout",
            artifact_name("quality_report", source.key),
            QualityReport,
        )
        if quality_model is None:
            quality_model = store.load_artifact(
                project.id, "layout", "quality_report", QualityReport
            )
        quality = (
            quality_model.model_dump(mode="json")
            if quality_model
            else {}
        )
        with st.expander("Quality report", expanded=False):
            _render_quality(quality)

        pages_model = store.load_artifact(
            project.id,
            "layout",
            artifact_name("pages", source.key),
            PageBundle,
        )
        if pages_model is None:
            pages_model = store.load_artifact(
                project.id, "layout", "pages", PageBundle
            )
        pages = (
            [page.model_dump(mode="json") for page in pages_model.pages]
            if pages_model
            else []
        )
        if pages:
            st.markdown("Pages")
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

    st.markdown("### Re-letter pages")
    st.caption(
        "Rebuilds every style's pages and PDF with the current bubble placement. "
        "Panel illustrations are not touched."
    )
    if st.button("Re-letter pages", key=f"reletter-{project.id}"):
        st.session_state["pending-action"] = {
            "kind": "reletter",
            "project_id": project.id,
        }
        st.rerun()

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
                    "Only lettering and every style's PDF are rebuilt. Every panel "
                    "illustration stays exactly as approved."
                )
                if st.button("Apply edit", key=f"edit-apply-{project.id}"):
                    st.session_state["pending-action"] = {
                        "kind": "edit",
                        "project_id": project.id,
                        "line_id": line_id,
                        "text": new_text,
                        "panel_id": lines[line_id][0],
                    }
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
    if st.session_state.get("pending-action") is not None:
        run_pending_action(services)
        return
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
            styles = project.source.effective_styles()
            state = initial_state(
                project_id=project.id,
                source_title=project.title,
                brief=project.source.brief,
                configuration=project.configuration.model_dump(mode="json"),
                style_description=project.source.style_description,
                style_sources=[
                    source.model_dump(mode="json") for source in styles
                ],
            )
            st.session_state["pending-action"] = {
                "kind": "start",
                "project_id": project.id,
                "state": state,
            }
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
            st.session_state["pending-action"] = {
                "kind": "resume",
                "project_id": project_id,
                "decision": None,
            }
            st.rerun()
        return

    checkpoint = payload.get("checkpoint")
    if checkpoint == "creative":
        decision = creative_view(payload, project_id)
    elif checkpoint == "storyboard":
        decision = storyboard_view(
            payload, project_id, services=services, demo=settings.is_demo
        )
    elif checkpoint == "assets":
        decision = assets_view(
            payload,
            project_id,
            int(payload.get("revision", 0)),
            services=services,
        )
    elif checkpoint == "artwork":
        decision = artwork_view(
            payload,
            project_id,
            int(payload.get("revision", 0)),
            services=services,
        )
    else:
        st.warning(f"Unknown checkpoint: {checkpoint}")
        return

    if decision is not None:
        st.session_state["pending-action"] = {
            "kind": "resume",
            "project_id": project_id,
            "decision": decision,
        }
        st.rerun()


if __name__ == "__main__":
    main()
