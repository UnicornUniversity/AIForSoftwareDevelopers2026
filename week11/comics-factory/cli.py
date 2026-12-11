"""Headless Comic Factory: the same workflow without Streamlit.

    python cli.py list
    python cli.py new --file data/demo/little-red-riding-hood.txt --pages 6
    python cli.py status project-001
    python cli.py approve project-001
    python cli.py revise project-001 --feedback "Make the wolf less friendly"
    python cli.py regenerate project-001 --panel panel-003 --feedback "Brighter"

Approval checkpoints are mandatory here too: `approve` is an explicit command,
never a default.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from langgraph.types import Command

from comic_factory.config import ConfigError, load_settings
from comic_factory.editing import EditError, update_dialogue
from comic_factory.graph.checkpoints import sqlite_checkpointer
from comic_factory.graph.state import initial_state
from comic_factory.graph.workflow import build_workflow, pending_interrupt, project_config
from comic_factory.inputs import InputError, read_document
from comic_factory.progress import ConsoleProgress
from comic_factory.schemas import ComicConfiguration, StyleSource
from comic_factory.services import build_services
from comic_factory.storage import StoreError
from comic_factory.styles import (
    encode_panel,
    style_key,
    style_name,
    unique_keys,
)


def _services():
    settings = load_settings()
    return build_services(settings, progress=ConsoleProgress())


def _resume(services, project_id: str, decision: dict) -> tuple[dict, object | None]:
    services.store.load_project(project_id)  # clear error for an unknown id
    with sqlite_checkpointer(services.settings.db_path) as saver:
        graph = build_workflow(services, saver)
        cfg = project_config(project_id)
        graph.invoke(Command(resume=decision), cfg)
        snapshot = graph.get_state(cfg)
        return dict(snapshot.values or {}), pending_interrupt(snapshot)


def _state(services, project_id: str) -> tuple[dict, object | None]:
    services.store.load_project(project_id)  # clear error for an unknown id
    with sqlite_checkpointer(services.settings.db_path) as saver:
        graph = build_workflow(services, saver)
        snapshot = graph.get_state(project_config(project_id))
        return dict(snapshot.values or {}), pending_interrupt(snapshot)


def _print_status(project_id: str, values: dict, payload: object | None) -> None:
    stage = values.get("stage", "unknown")
    print(f"{project_id}: stage={stage}")
    if values.get("error"):
        print(f"error: {values['error']}")
    if payload:
        print(f"pending checkpoint: {payload.get('checkpoint')}")
        if payload.get("checkpoint") == "storyboard":
            print(
                f"  styles={len(payload.get('styles', []))} "
                f"panels={len(payload.get('panels', []))} "
                f"pages={payload.get('page_count')}"
            )
        if payload.get("checkpoint") == "assets":
            for style in payload.get("styles", []):
                print(
                    f"  {style['key']}: characters={len(style.get('characters', []))} "
                    f"backgrounds={len(style.get('backgrounds', []))}"
                )
        if payload.get("checkpoint") == "artwork":
            for style in payload.get("styles", []):
                ready = sum(
                    1 for panel in style.get("panels", []) if panel.get("path")
                )
                print(
                    f"  {style['key']}: panels_with_images={ready}/"
                    f"{len(style.get('panels', []))}"
                )
        sketches = payload.get("sketch_pages", [])
        if sketches:
            print(
                f"  mockups={len(sketches)} page(s), e.g. {sketches[0]['path']}"
            )
    if values.get("pdf_paths"):
        for key, relative in values["pdf_paths"].items():
            print(f"pdf [{key}]: {relative}")
    elif values.get("pdf_path"):
        print(f"pdf: {values['pdf_path']}")


def cmd_list(services, args) -> int:
    projects = services.store.list_projects()
    if not projects:
        print("No projects yet.")
        return 0
    for project in projects:
        print(f"{project.id:12} {project.stage:22} {project.title}")
    return 0


def cmd_new(services, args) -> int:
    if args.file:
        text, file_title = read_document(args.file)
        title = args.title or file_title
    elif args.text:
        text = args.text
        title = args.title or (text.strip().splitlines()[0][:80] if text.strip() else "Untitled")
    else:
        print("error: give --file or --text", file=sys.stderr)
        return 2

    style_sources: list[StyleSource] = []
    inline = (args.style or "").strip()
    if inline:
        style_sources.append(
            StyleSource(
                key=style_key("inline"),
                name="Inline style",
                description=inline,
            )
        )
    for style_file in args.style_file or []:
        file_style, _ = read_document(style_file)
        path = Path(style_file)
        style_sources.append(
            StyleSource(
                key=style_key(path.stem),
                name=style_name(path),
                description=file_style.strip(),
                source_path=str(path),
            )
        )
    style_sources = unique_keys(style_sources)
    if not style_sources:
        style_sources = [
            StyleSource(
                key="custom",
                name="Custom style",
                description="",
            )
        ]

    configuration = ComicConfiguration(
        language=args.language,
        orientation=args.orientation,
        target_pages=args.pages,
        audience=args.audience,
        panel_density=args.panel_density,
        dialogue_density=args.dialogue_density,
    )
    project = services.store.create_project(
        title=title,
        text=text,
        brief=args.brief or "",
        style_description=style_sources[0].description,
        style_sources=style_sources,
        configuration=configuration,
    )
    state = initial_state(
        project_id=project.id,
        source_title=project.title,
        brief=project.source.brief,
        configuration=configuration.model_dump(mode="json"),
        style_description=project.source.style_description,
        style_sources=[
            source.model_dump(mode="json") for source in style_sources
        ],
    )
    with sqlite_checkpointer(services.settings.db_path) as saver:
        graph = build_workflow(services, saver)
        cfg = project_config(project.id)
        graph.invoke(state, cfg)
        snapshot = graph.get_state(cfg)
        values = dict(snapshot.values or {})
        payload = pending_interrupt(snapshot)
    _print_status(project.id, values, payload)
    return 0 if not values.get("error") else 1


def cmd_status(services, args) -> int:
    try:
        project = services.store.load_project(args.project)
    except StoreError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    values, payload = _state(services, project.id)
    if not values:
        values = {"stage": project.stage}
    _print_status(project.id, values, payload)
    project = services.store.load_project(project.id)
    print("approvals:")
    for approval in project.approvals:
        print(
            f"  {approval.checkpoint:10} {approval.decision:18} "
            f"rev={approval.revision} feedback={approval.feedback[:60]!r}"
        )
    return 0


def _decide(services, project_id: str, decision: dict) -> int:
    values, payload = _resume(services, project_id, decision)
    _print_status(project_id, values, payload)
    return (
        0
        if values.get("stage") not in ("failed", "blocked")
        else 1
    )


def cmd_approve(services, args) -> int:
    return _decide(
        services, args.project, {"action": "approve", "feedback": args.feedback or ""}
    )


def cmd_revise(services, args) -> int:
    if not args.feedback:
        print("error: --feedback is required", file=sys.stderr)
        return 2
    _, payload = _state(services, args.project)
    if payload and payload.get("checkpoint") in ("assets", "artwork"):
        print(
            "error: at the assets/artwork checkpoint use "
            "`regenerate-assets --asset ...` or `regenerate --panel ...`",
            file=sys.stderr,
        )
        return 2
    return _decide(
        services,
        args.project,
        {"action": "revise", "feedback": args.feedback},
    )


def cmd_regenerate(services, args) -> int:
    if not args.panel:
        print("error: give at least one --panel", file=sys.stderr)
        return 2
    _, payload = _state(services, args.project)
    if not payload or payload.get("checkpoint") != "artwork":
        print("error: project is not at the artwork checkpoint", file=sys.stderr)
        return 2
    panels = [
        encode_panel(args.style, panel) if args.style else panel
        for panel in args.panel
    ]
    return _decide(
        services,
        args.project,
        {
            "action": "regenerate",
            "panels": panels,
            "feedback": args.feedback or "",
        },
    )


def cmd_regenerate_assets(services, args) -> int:
    if not args.asset:
        print("error: give at least one --asset", file=sys.stderr)
        return 2
    _, payload = _state(services, args.project)
    if not payload or payload.get("checkpoint") != "assets":
        print(
            "error: project is not at the assets checkpoint", file=sys.stderr
        )
        return 2
    return _decide(
        services,
        args.project,
        {
            "action": "regenerate",
            "assets": args.asset,
            "feedback": args.feedback or "",
        },
    )


def cmd_edit_line(services, args) -> int:
    try:
        pdfs = update_dialogue(
            services,
            args.project,
            line_id=args.line,
            text=args.text,
            panel_id=args.panel,
        )
    except EditError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for key, pdf in pdfs.items():
        print(f"updated [{key}]; pdf: {pdf}")
    return 0


def cmd_export(services, args) -> int:
    try:
        project = services.store.load_project(args.project)
    except StoreError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    styles = project.source.effective_styles()
    printed = 0
    for source in styles:
        pdf = services.store.pdf_path(project.id, source.key)
        if pdf.exists():
            print(f"{source.key}: {pdf}")
            printed += 1
    legacy = services.store.pdf_path(project.id)
    if not printed and legacy.exists():
        print(legacy)
        printed += 1
    if not printed:
        print("error: no PDF yet; the project must reach 'complete'", file=sys.stderr)
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Comic Factory headless CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list projects")

    new = sub.add_parser("new", help="create a project and run to the first checkpoint")
    new.add_argument("--file", help="story file (.txt, .md, .docx, .pdf)")
    new.add_argument("--text", help="story text instead of a file")
    new.add_argument("--title")
    new.add_argument("--brief", default="")
    new.add_argument(
        "--style",
        default="",
        help="textual description of the desired visual style",
    )
    new.add_argument(
        "--style-file",
        action="append",
        help=(
            "read a visual style guide from a .txt, .md, .docx or .pdf; repeat "
            "to produce one comic per style"
        ),
    )
    new.add_argument("--pages", type=int, default=6)
    new.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait")
    new.add_argument("--language", default="en")
    new.add_argument("--audience", default="general readers")
    new.add_argument(
        "--panel-density", choices=["sparse", "balanced", "dense"], default="balanced"
    )
    new.add_argument(
        "--dialogue-density", choices=["low", "medium", "high"], default="medium"
    )

    status = sub.add_parser("status", help="show stage, approvals and pending checkpoint")
    status.add_argument("project")

    approve = sub.add_parser("approve", help="approve the pending checkpoint")
    approve.add_argument("project")
    approve.add_argument("--feedback", default="")

    revise = sub.add_parser("revise", help="request changes at a creative/storyboard checkpoint")
    revise.add_argument("project")
    revise.add_argument("--feedback", required=True)

    regen = sub.add_parser("regenerate", help="regenerate selected panels at the artwork checkpoint")
    regen.add_argument("project")
    regen.add_argument("--panel", action="append", required=True)
    regen.add_argument(
        "--style",
        help="style key; omit to regenerate the panel in every style",
    )
    regen.add_argument("--feedback", default="")

    regen_assets = sub.add_parser(
        "regenerate-assets",
        help="regenerate selected character or background plates",
    )
    regen_assets.add_argument("project")
    regen_assets.add_argument(
        "--asset",
        action="append",
        required=True,
        help="<style>::character::<char-id> or <style>::background::<loc-id>",
    )
    regen_assets.add_argument("--feedback", default="")

    edit = sub.add_parser(
        "edit-line",
        help="change one dialogue line and re-letter pages (no image regeneration)",
    )
    edit.add_argument("project")
    edit.add_argument("--line", required=True, help="dialogue id, e.g. dlg-001")
    edit.add_argument("--text", required=True)
    edit.add_argument("--panel", help="optional panel id to disambiguate")

    export = sub.add_parser("export", help="print the path to the finished PDF")
    export.add_argument("project")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        services = _services()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    handlers = {
        "list": cmd_list,
        "new": cmd_new,
        "status": cmd_status,
        "approve": cmd_approve,
        "revise": cmd_revise,
        "regenerate": cmd_regenerate,
        "regenerate-assets": cmd_regenerate_assets,
        "edit-line": cmd_edit_line,
        "export": cmd_export,
    }
    try:
        return handlers[args.command](services, args)
    except (InputError, StoreError, ConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
