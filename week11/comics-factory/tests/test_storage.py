"""Area 13: artifact versioning, dependency tracking and project reopening."""

from __future__ import annotations

from comic_factory.schemas import StoryAnalysis
from comic_factory.storage import ProjectStore, hash_text

from .factories import make_story


def test_create_project_writes_the_documented_layout(store):
    style = "Warm watercolor storybook illustration; soft pencil outlines."
    project = store.create_project(
        title="Tale", text="Once upon a time.", brief="Keep it short.",
        style_description=style,
    )
    folder = store.project_dir(project.id)
    for relative in (
        "project.json",
        "manifest.json",
        "source/original_story.txt",
        "source/creative_brief.json",
        "source/visual_style.txt",
        "analysis",
        "creative",
        "storyboard",
        "layout",
        "images/characters",
        "images/panels",
        "pages",
        "output",
    ):
        assert (folder / relative).exists(), relative
    assert store.read_text(project.id, "source/original_story.txt") == "Once upon a time."
    assert store.read_text(project.id, "source/visual_style.txt") == style
    assert project.source.style_description == style


def test_artifacts_are_versioned_and_listed_in_the_manifest(store):
    project = store.create_project(title="Tale", text="Once.")
    story = make_story()
    first = store.save_artifact(project.id, "analysis", "story_analysis", story)
    second = store.save_artifact(project.id, "analysis", "story_analysis", story)
    assert (first, second) == (1, 2)
    manifest = store.load_manifest(project.id)
    assert manifest.artifact_versions["analysis/story_analysis"] == 2
    assert "analysis/story_analysis" in manifest.artifact_hashes
    versions = sorted((store.project_dir(project.id) / "versions").glob("*.json"))
    assert [path.name for path in versions] == [
        "analysis__story_analysis.v001.json",
        "analysis__story_analysis.v002.json",
    ]
    loaded = store.load_artifact(project.id, "analysis", "story_analysis", StoryAnalysis)
    assert loaded is not None and loaded.title == story.title


def test_dependencies_detect_changes_and_missing_outputs(store):
    project = store.create_project(title="Tale", text="Once.")
    output = store.path(project.id, "images", "panels", "panel-001.png")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(b"image")
    deps = {"prompt": hash_text("a"), "style": hash_text("b")}
    store.set_dependencies(
        project.id, "panel_image/panel-001", deps, output="images/panels/panel-001.png"
    )
    assert store.dependency_matches(project.id, "panel_image/panel-001", deps)
    assert not store.dependency_matches(
        project.id, "panel_image/panel-001", {"prompt": hash_text("changed")}
    )
    output.unlink()
    assert not store.dependency_matches(project.id, "panel_image/panel-001", deps)


def test_projects_can_be_reopened_and_listed(store):
    first = store.create_project(title="First", text="One.")
    second = store.create_project(title="Second", text="Two.")
    assert store.next_project_id() == "project-003"
    projects = store.list_projects()
    assert {project.id for project in projects} == {first.id, second.id}
    reopened = store.load_project(first.id)
    assert reopened.title == "First"
    fresh = ProjectStore(store.root)
    assert fresh.load_project(first.id).title == "First"


def test_approvals_are_recorded_on_the_project_and_manifest(store):
    project = store.create_project(title="Tale", text="Once.")
    store.record_approval(project.id, "creative", "changes_requested", "More tension", 0)
    store.record_approval(project.id, "creative", "approved", "", 1)
    reloaded = store.load_project(project.id)
    assert [approval.decision for approval in reloaded.approvals] == [
        "changes_requested",
        "approved",
    ]
    assert reloaded.revision_count["creative"] == 1
    manifest = store.load_manifest(project.id)
    assert len(manifest.approvals) == 2


def test_atomic_write_retries_a_transient_windows_lock(store, monkeypatch):
    """A scanner holding the temp file briefly must not fail a whole run."""
    from comic_factory.storage import project_store

    real_replace = project_store.os.replace
    calls = {"count": 0}

    def flaky_replace(src, dst, *args, **kwargs):
        calls["count"] += 1
        if calls["count"] <= 2:
            raise PermissionError(13, "Access is denied")
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(project_store.os, "replace", flaky_replace)
    project = store.create_project(title="Tale", text="Once.")
    assert calls["count"] >= 3
    assert store.load_project(project.id).title == "Tale"
    assert not list(store.project_dir(project.id).glob("*.tmp"))
