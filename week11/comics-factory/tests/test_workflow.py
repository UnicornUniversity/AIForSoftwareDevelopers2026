"""Areas 12 and 14: mandatory checkpoints, restart, revisions, selective regen."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from langgraph.types import Command

from comic_factory.agents import StoryboardSketch
from comic_factory.graph.checkpoints import sqlite_checkpointer
from comic_factory.graph.state import initial_state
from comic_factory.graph.workflow import build_workflow, pending_interrupt, project_config
from comic_factory.schemas import ImageResultBundle
from comic_factory.services import build_services
from comic_factory.styles import encode_panel


def style_key(project) -> str:
    return project.source.effective_styles()[0].key


def begin(services, project, *, graph=None):
    graph = graph or build_workflow(services)
    cfg = project_config(project.id)
    state = initial_state(
        project_id=project.id,
        source_title=project.title,
        brief=project.source.brief,
        configuration=project.configuration.model_dump(mode="json"),
        style_description=project.source.style_description,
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
    assert payload["sketch_pages"]
    assert all(Path(page["path"]).exists() for page in payload["sketch_pages"])
    assert all(Path(panel["sketch"]).exists() for panel in payload["panels"])
    assert any(panel["cast"] for panel in payload["panels"])
    assert any(panel["visual"] for panel in payload["panels"])
    rebuilt = StoryboardSketch.from_store(services.store, demo_project.id)
    assert rebuilt is not None and rebuilt.pages

    approve(graph, cfg)
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "assets"
    assert payload["styles"] and payload["styles"][0]["characters"]
    assert payload["styles"][0]["backgrounds"]

    approve(graph, cfg)
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "artwork"
    assert payload["styles"]
    assert payload["pages"] and all(Path(page["path"]).exists() for page in payload["pages"])
    assert all(
        Path(character["path"]).exists()
        for style in payload["styles"]
        for character in style["character_references"]
        if character["path"]
    )

    values = approve(graph, cfg)
    assert values["stage"] == "complete"
    assert values["quality_reports_by_style"]
    key = style_key(demo_project)
    pdf = services.store.pdf_path(demo_project.id, key)
    assert pdf.exists() and pdf.stat().st_size > 0

    project = services.store.load_project(demo_project.id)
    assert [(a.checkpoint, a.decision) for a in project.approvals] == [
        ("creative", "approved"),
        ("storyboard", "approved"),
        ("assets", "approved"),
        ("artwork", "approved"),
    ]
    assert services.store.load_manifest(demo_project.id).artifact_versions[
        "analysis/story_analysis"
    ] == 1


def test_no_output_before_the_four_checkpoints(services, demo_project):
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
    assert pending(graph, cfg)["checkpoint"] == "assets"


def test_selective_panel_regeneration_changes_only_the_target(services, demo_project):
    graph, cfg = begin(services, demo_project)
    approve(graph, cfg)
    approve(graph, cfg)
    approve(graph, cfg)
    payload = pending(graph, cfg)
    store = services.store
    key = style_key(demo_project)

    panel_paths = {
        panel["panel_id"]: store.panel_image_path(
            demo_project.id, panel["panel_id"], key
        )
        for panel in payload["panels"]
    }
    before = {panel_id: path.stat().st_mtime_ns for panel_id, path in panel_paths.items()}

    values = decide(
        graph,
        cfg,
        {
            "action": "regenerate",
            "panels": [encode_panel(key, "panel-002")],
            "feedback": "Make it brighter.",
        },
    )
    after = {panel_id: path.stat().st_mtime_ns for panel_id, path in panel_paths.items()}
    changed = [panel_id for panel_id in before if before[panel_id] != after[panel_id]]
    assert changed == ["panel-002"]
    assert values["stage"] == "artwork_approval"

    # Regenerating one panel must not drop the other panels from the state or
    # from the persisted image_results artifact.
    results = {
        item["panel_id"]: item
        for item in values["image_results_by_style"][key]
    }
    assert set(results) == set(panel_paths)
    assert all(item["path"] for item in results.values())
    saved = store.load_artifact(
        demo_project.id,
        "layout",
        f"image_results__{key}",
        ImageResultBundle,
    )
    assert saved is not None
    assert {item.panel_id for item in saved.results} == set(panel_paths)

    values = approve(graph, cfg)
    assert values["stage"] == "complete"
    assert services.store.pdf_path(demo_project.id, key).exists()


def test_regenerate_without_a_panel_re_presents_the_gate(services, demo_project):
    graph, cfg = begin(services, demo_project)
    approve(graph, cfg)
    approve(graph, cfg)
    approve(graph, cfg)
    assert pending(graph, cfg)["checkpoint"] == "artwork"
    values = decide(graph, cfg, {"action": "regenerate", "panels": []})
    assert values["stage"] == "artwork_approval"
    assert "Select at least one panel" in (values["error"] or "")
    assert pending(graph, cfg)["checkpoint"] == "artwork"


def _multi_style_project(store):
    from comic_factory.demo import demo_story
    from comic_factory.schemas import ComicConfiguration, StyleSource

    text, title = demo_story()
    styles = [
        StyleSource(
            key="classic-fantasy-dnd",
            name="Classic fantasy",
            description="High fantasy oil painting, heroic, warm.",
        ),
        StyleSource(
            key="blade-runner",
            name="Blade Runner",
            description="Rain-soaked neo-noir cyberpunk with neon reflections.",
        ),
    ]
    project = store.create_project(
        title=title,
        text=text,
        style_sources=styles,
        configuration=ComicConfiguration(target_pages=2),
    )
    return project, styles


def test_two_styles_produce_two_comics_from_one_approved_base(services, store):
    project, styles = _multi_style_project(store)
    graph = build_workflow(services)
    cfg = project_config(project.id)
    graph.invoke(
        initial_state(
            project_id=project.id,
            source_title=project.title,
            brief="",
            configuration=project.configuration.model_dump(mode="json"),
            style_sources=[style.model_dump(mode="json") for style in styles],
        ),
        cfg,
    )
    for _ in range(4):
        assert pending(graph, cfg) is not None
        graph.invoke(Command(resume={"action": "approve"}), cfg)

    values = graph.get_state(cfg).values
    assert values["stage"] == "complete"
    assert set(values["pdf_paths"]) == {style.key for style in styles}
    for style in styles:
        pdf = store.pdf_path(project.id, style.key)
        assert pdf.exists() and pdf.stat().st_size > 0
        assert list(
            (store.project_dir(project.id) / "images" / "panels" / style.key).glob(
                "*.png"
            )
        )
        assert list(
            (store.project_dir(project.id) / "images" / "backgrounds" / style.key).glob(
                "*.png"
            )
        )
    # The base is written once; only style-specific artwork differs.
    manifest = store.load_manifest(project.id)
    assert manifest.artifact_versions["storyboard/storyboard"] == 1
    assert manifest.artifact_versions["analysis/story_analysis"] == 1


def test_assets_gate_regenerates_only_the_selected_character(services, store):
    project, styles = _multi_style_project(store)
    graph = build_workflow(services)
    cfg = project_config(project.id)
    graph.invoke(
        initial_state(
            project_id=project.id,
            source_title=project.title,
            brief="",
            configuration=project.configuration.model_dump(mode="json"),
            style_sources=[style.model_dump(mode="json") for style in styles],
        ),
        cfg,
    )
    approve(graph, cfg)  # creative
    approve(graph, cfg)  # storyboard
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "assets"
    key = styles[0].key
    characters = payload["styles"][0]["characters"]
    target = characters[0]["id"]
    paths = {
        item["id"]: store.character_image_path(project.id, item["id"], key)
        for item in characters
    }
    background_paths = {
        item["id"]: store.background_image_path(project.id, item["id"], key)
        for item in payload["styles"][0]["backgrounds"]
    }
    other_key = styles[1].key
    other_paths = {
        item["id"]: store.character_image_path(project.id, item["id"], other_key)
        for item in payload["styles"][1]["characters"]
    }
    before = {cid: path.stat().st_mtime_ns for cid, path in paths.items()}
    before_bg = {
        bid: path.stat().st_mtime_ns for bid, path in background_paths.items()
    }
    before_other = {
        cid: path.stat().st_mtime_ns for cid, path in other_paths.items()
    }
    import time

    time.sleep(0.02)
    values = decide(
        graph,
        cfg,
        {
            "action": "regenerate",
            "assets": [f"{key}::character::{target}"],
            "feedback": "Older face.",
        },
    )
    after = {cid: path.stat().st_mtime_ns for cid, path in paths.items()}
    after_bg = {
        bid: path.stat().st_mtime_ns for bid, path in background_paths.items()
    }
    after_other = {
        cid: path.stat().st_mtime_ns for cid, path in other_paths.items()
    }
    changed = [cid for cid in before if before[cid] != after[cid]]
    assert changed == [target]
    assert after_bg == before_bg
    assert after_other == before_other
    assert values["stage"] == "asset_approval"
    # A selective regeneration must not erase the other style's refs from state.
    assert set(values["character_references_by_style"]) == {key, other_key}
    assert values["character_references_by_style"][other_key]
    assert values["character_references_by_style"][key]
    # No artwork exists before the assets are approved.
    assert not list(
        (store.project_dir(project.id) / "images" / "panels" / key).glob("*.png")
    )


def test_artwork_regeneration_is_scoped_to_one_style(services, store):
    project, styles = _multi_style_project(store)
    graph = build_workflow(services)
    cfg = project_config(project.id)
    graph.invoke(
        initial_state(
            project_id=project.id,
            source_title=project.title,
            brief="",
            configuration=project.configuration.model_dump(mode="json"),
            style_sources=[style.model_dump(mode="json") for style in styles],
        ),
        cfg,
    )
    for _ in range(3):
        approve(graph, cfg)
    payload = pending(graph, cfg)
    assert payload["checkpoint"] == "artwork"
    key = styles[0].key
    other = styles[1].key
    target = payload["styles"][0]["panels"][1]["panel_id"]
    paths = {
        style["key"]: {
            panel["panel_id"]: store.panel_image_path(
                project.id, panel["panel_id"], style["key"]
            )
            for panel in style["panels"]
        }
        for style in payload["styles"]
    }
    before = {
        style: {
            panel: path.stat().st_mtime_ns for panel, path in items.items()
        }
        for style, items in paths.items()
    }
    import time

    time.sleep(0.02)
    values = decide(
        graph,
        cfg,
        {
            "action": "regenerate",
            "panels": [encode_panel(key, target)],
            "feedback": "Brighter.",
        },
    )
    assert set(values["image_results_by_style"]) == {key, other}
    assert set(values["pages_by_style"]) == {key, other}
    assert set(values["lettering_reports_by_style"]) == {key, other}
    after = {
        style: {
            panel: path.stat().st_mtime_ns for panel, path in items.items()
        }
        for style, items in paths.items()
    }
    assert before[key][target] != after[key][target]
    assert all(
        before[key][panel] == after[key][panel]
        for panel in before[key]
        if panel != target
    )
    assert all(
        before[other][panel] == after[other][panel] for panel in before[other]
    )


def test_assets_gate_can_regenerate_a_background_alone(services, store):
    project, styles = _multi_style_project(store)
    graph = build_workflow(services)
    cfg = project_config(project.id)
    graph.invoke(
        initial_state(
            project_id=project.id,
            source_title=project.title,
            brief="",
            configuration=project.configuration.model_dump(mode="json"),
            style_sources=[style.model_dump(mode="json") for style in styles],
        ),
        cfg,
    )
    approve(graph, cfg)
    approve(graph, cfg)
    payload = pending(graph, cfg)
    key = styles[0].key
    target = payload["styles"][0]["backgrounds"][0]["id"]
    bg_paths = {
        item["id"]: store.background_image_path(project.id, item["id"], key)
        for item in payload["styles"][0]["backgrounds"]
    }
    char_paths = {
        item["id"]: store.character_image_path(project.id, item["id"], key)
        for item in payload["styles"][0]["characters"]
    }
    before_bg = {bid: p.stat().st_mtime_ns for bid, p in bg_paths.items()}
    before_char = {cid: p.stat().st_mtime_ns for cid, p in char_paths.items()}
    import time

    time.sleep(0.02)
    decide(
        graph,
        cfg,
        {
            "action": "regenerate",
            "assets": [f"{key}::background::{target}"],
            "feedback": "Colder light.",
        },
    )
    after_bg = {bid: p.stat().st_mtime_ns for bid, p in bg_paths.items()}
    after_char = {cid: p.stat().st_mtime_ns for cid, p in char_paths.items()}
    assert [bid for bid in before_bg if before_bg[bid] != after_bg[bid]] == [target]
    assert after_char == before_char


def test_shared_base_and_style_prompts_are_isolated(services, store):
    project, styles = _multi_style_project(store)
    graph = build_workflow(services)
    cfg = project_config(project.id)
    graph.invoke(
        initial_state(
            project_id=project.id,
            source_title=project.title,
            brief="",
            configuration=project.configuration.model_dump(mode="json"),
            style_sources=[style.model_dump(mode="json") for style in styles],
        ),
        cfg,
    )
    calls = list(services.llm.calls)
    creative_prompts = [
        user for stage, _, user in calls if stage == "creative_direction"
    ]
    assert creative_prompts
    base_prompt = creative_prompts[-1]
    assert "Rain-soaked" not in base_prompt
    assert "High fantasy" not in base_prompt
    assert "style-neutral" in base_prompt

    approve(graph, cfg)  # creative -> story production -> storyboard gate
    shared_stages = {
        "storyboard_scenes",
        "storyboard_panels",
        "comic_script",
        "page_layout",
    }
    shared_prompts = [
        (stage, user)
        for stage, _, user in services.llm.calls
        if stage in shared_stages
    ]
    assert shared_prompts
    for stage, user in shared_prompts:
        assert "Rain-soaked" not in user, stage
        assert "High fantasy" not in user, stage

    bible_prompts = [
        user for stage, _, user in services.llm.calls if stage == "visual_bible"
    ]
    assert len(bible_prompts) == 2
    fantasy = next(
        user for user in bible_prompts if "traditional fantasy oil painting" in user
    )
    cyber = next(
        user for user in bible_prompts if "painterly neo-noir" in user
    )
    assert "neo-noir" not in fantasy
    assert "traditional fantasy oil painting" not in cyber
