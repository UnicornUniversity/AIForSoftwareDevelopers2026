"""Areas 12 and 14: mandatory checkpoints, restart, revisions, selective regen."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from langgraph.types import Command

from comic_factory.graph.checkpoints import sqlite_checkpointer
from comic_factory.graph.state import initial_state
from comic_factory.graph.workflow import build_workflow, pending_interrupt, project_config
from comic_factory.services import build_services


def begin(services, project, *, graph=None):
    graph = graph or build_workflow(services)
    cfg = project_config(project.id)
    state = initial_state(
        project_id=project.id,
        source_title=project.title,
        brief=project.source.brief,
        configuration=project.configuration.model_dump(mode="json"),
        reference_paths=project.source.reference_paths,
    )
    graph.invoke(state, cfg)
    return graph, cfg


def pending(graph, cfg):
    return pending_interrupt(graph.get_state(cfg))


def decide(graph, cfg, decision):
    return graph.invoke(Command(resume=decision), cfg)


def approve(graph, cfg):
    return decide(graph, cfg, {"action": "approve"})


def test_full_demo_run_reaches_a_pdf(services, demo_project):
    graph, cfg = begin(services, demo_project)
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "creative"
    assert payload["characters"]
    assert not services.store.pdf_path(demo_project.id).exists()

    approve(graph, cfg)
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "storyboard"
    assert payload["panels"] and payload["page_count"] >= 1

    approve(graph, cfg)
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "artwork"
    assert payload["pages"] and all(Path(page["path"]).exists() for page in payload["pages"])

    values = approve(graph, cfg)
    assert values["stage"] == "complete"
    assert values["quality_report"]["overall"] == "pass"
    pdf = services.store.pdf_path(demo_project.id)
    assert pdf.exists() and pdf.stat().st_size > 0

    project = services.store.load_project(demo_project.id)
    assert [(a.checkpoint, a.decision) for a in project.approvals] == [
        ("creative", "approved"),
        ("storyboard", "approved"),
        ("artwork", "approved"),
    ]
    assert services.store.load_manifest(demo_project.id).artifact_versions[
        "analysis/story_analysis"
    ] == 1


def test_no_output_before_the_three_checkpoints(services, demo_project):
    graph, cfg = begin(services, demo_project)
    store = services.store
    assert store.load_project(demo_project.id).approvals == []
    assert not store.pdf_path(demo_project.id).exists()
    assert not list((store.project_dir(demo_project.id) / "pages").glob("*.png"))

    approve(graph, cfg)  # creative only
    project = store.load_project(demo_project.id)
    assert [(a.checkpoint, a.decision) for a in project.approvals] == [
        ("creative", "approved")
    ]


def test_project_resumes_from_sqlite_in_a_new_connection(services, demo_project):
    with sqlite_checkpointer(services.settings.db_path) as saver:
        graph, cfg = begin(services, demo_project, graph=build_workflow(services, saver))
        assert pending(graph, cfg)["checkpoint"] == "creative"

    with sqlite_checkpointer(services.settings.db_path) as saver:
        graph = build_workflow(services, saver)
        cfg = project_config(demo_project.id)
        assert pending(graph, cfg)["checkpoint"] == "creative"
        decide(graph, cfg, {"action": "approve"})
        assert pending(graph, cfg)["checkpoint"] == "storyboard"


def test_revision_limit_blocks_instead_of_looping(store, demo_project, settings):
    limited = replace(settings, max_revisions=1)
    services = build_services(limited, store=store)
    graph, cfg = begin(services, demo_project)

    decide(graph, cfg, {"action": "revise", "feedback": "More tension."})
    assert pending(graph, cfg)["checkpoint"] == "creative"

    values = decide(graph, cfg, {"action": "revise", "feedback": "Again."})
    assert values["stage"] == "blocked"
    assert "limit" in (values["error"] or "").lower()
    assert pending(graph, cfg) is None
    assert store.load_project(demo_project.id).status == "blocked"


def test_storyboard_revision_round_trip(services, demo_project):
    graph, cfg = begin(services, demo_project)
    approve(graph, cfg)
    assert pending(graph, cfg)["checkpoint"] == "storyboard"

    decide(graph, cfg, {"action": "revise", "feedback": "Merge the first two panels."})
    assert pending(graph, cfg)["checkpoint"] == "storyboard"
    project = services.store.load_project(demo_project.id)
    assert any(
        approval.checkpoint == "storyboard"
        and approval.decision == "changes_requested"
        for approval in project.approvals
    )

    approve(graph, cfg)
    assert pending(graph, cfg)["checkpoint"] == "artwork"


def test_selective_panel_regeneration_changes_only_the_target(services, demo_project):
    graph, cfg = begin(services, demo_project)
    approve(graph, cfg)
    approve(graph, cfg)
    payload = pending(graph, cfg)
    store = services.store

    panel_paths = {
        panel["panel_id"]: store.panel_image_path(demo_project.id, panel["panel_id"])
        for panel in payload["panels"]
    }
    before = {panel_id: path.stat().st_mtime_ns for panel_id, path in panel_paths.items()}

    values = decide(
        graph,
        cfg,
        {
            "action": "regenerate",
            "panels": ["panel-002"],
            "feedback": "Make it brighter.",
        },
    )
    after = {panel_id: path.stat().st_mtime_ns for panel_id, path in panel_paths.items()}
    changed = [panel_id for panel_id in before if before[panel_id] != after[panel_id]]
    assert changed == ["panel-002"]
    assert values["stage"] == "artwork_approval"

    values = approve(graph, cfg)
    assert values["stage"] == "complete"
    assert services.store.pdf_path(demo_project.id).exists()


def test_regenerate_without_a_panel_re_presents_the_gate(services, demo_project):
    graph, cfg = begin(services, demo_project)
    approve(graph, cfg)
    approve(graph, cfg)
    assert pending(graph, cfg)["checkpoint"] == "artwork"
    values = decide(graph, cfg, {"action": "regenerate", "panels": []})
    assert values["stage"] == "artwork_approval"
    assert "Select at least one panel" in (values["error"] or "")
    assert pending(graph, cfg)["checkpoint"] == "artwork"
