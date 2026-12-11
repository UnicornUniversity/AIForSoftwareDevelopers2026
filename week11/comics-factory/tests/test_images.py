"""Area 8: image generation integration, caching and selective regeneration."""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image

from comic_factory.agents.image_generator import ImageGenerator
from comic_factory.config import IMAGE_SIZES, load_settings
from comic_factory.imagegen.forge import (
    ImageForgeBackend,
    ImageOutcome,
    ImageRequest,
    forge_available,
)

from .factories import (
    make_bible,
    make_layouts,
    make_script,
    make_specs,
    make_story,
    make_storyboard,
    make_style,
)


class RecordingBackend:
    name = "recording"
    model = "fake-image-model"

    def __init__(self):
        self.requests: list[ImageRequest] = []

    def generate(self, request: ImageRequest) -> ImageOutcome:
        self.requests.append(request)
        request.out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (48, 48), (120, 140, 160)).save(request.out_path)
        return ImageOutcome(
            path=request.out_path,
            status="ok",
            attempt=1,
            model=self.model,
            size=request.size or IMAGE_SIZES.get(request.aspect, "1024x1024"),
            quality=request.quality or "medium",
            duration_seconds=0.01,
        )


def build_case(store):
    story = make_story()
    board = make_storyboard(story)
    script = make_script(board)
    bible = make_bible(story, board)
    style = make_style()
    layouts = make_layouts(board)
    specs = make_specs(board, bible, layouts)
    project = store.create_project(title="Case", text="A tale.")
    anchor = store.character_image_path(project.id, "char-001")
    anchor.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), (200, 100, 80)).save(anchor)
    visual = bible.character("char-001")
    visual.canonical_reference = str(anchor.relative_to(store.project_dir(project.id)))
    visual.reference_status = "ready"
    return project, board, bible, style, specs, anchor


def test_generates_every_panel_with_a_character_anchor(store):
    project, board, bible, style, specs, anchor = build_case(store)
    backend = RecordingBackend()
    generator = ImageGenerator(backend)
    results = generator.generate(
        specs,
        storyboard=board,
        bible=bible,
        style=style,
        store=store,
        project_id=project.id,
    )
    assert len(results) == len(specs)
    assert all(result.status == "ok" for result in results)
    assert len(backend.requests) == len(specs)
    assert all(store.panel_image_path(project.id, spec.panel_id).exists() for spec in specs)
    assert all(request.base_image == anchor for request in backend.requests)


def test_image_generator_reports_progress(store):
    project, board, bible, style, specs, _anchor = build_case(store)
    seen: list[tuple[int, int, str]] = []
    generator = ImageGenerator(RecordingBackend())
    generator.generate(
        specs,
        storyboard=board,
        bible=bible,
        style=style,
        store=store,
        project_id=project.id,
        on_progress=lambda done, total, message: seen.append(
            (done, total, message)
        ),
    )
    assert seen
    assert all(total == len(specs) for _, total, _ in seen)
    assert seen[-1][0] == len(specs)


def test_second_run_skips_unchanged_panels(store):
    project, board, bible, style, specs, _anchor = build_case(store)
    backend = RecordingBackend()
    generator = ImageGenerator(backend)
    generator.generate(
        specs, storyboard=board, bible=bible, style=style,
        store=store, project_id=project.id,
    )
    first_calls = len(backend.requests)
    results = generator.generate(
        specs, storyboard=board, bible=bible, style=style,
        store=store, project_id=project.id,
    )
    assert len(backend.requests) == first_calls
    assert all(result.status == "skipped" for result in results)


def test_regenerating_one_panel_leaves_the_others_untouched(store):
    project, board, bible, style, specs, _anchor = build_case(store)
    backend = RecordingBackend()
    generator = ImageGenerator(backend)
    generator.generate(
        specs, storyboard=board, bible=bible, style=style,
        store=store, project_id=project.id,
    )
    paths = {
        spec.panel_id: store.panel_image_path(project.id, spec.panel_id)
        for spec in specs
    }
    before = {panel_id: path.stat().st_mtime_ns for panel_id, path in paths.items()}
    time.sleep(0.02)
    results = generator.generate(
        specs,
        storyboard=board,
        bible=bible,
        style=style,
        store=store,
        project_id=project.id,
        panel_ids=["panel-003"],
        force=True,
    )
    after = {panel_id: path.stat().st_mtime_ns for panel_id, path in paths.items()}
    changed = [panel_id for panel_id in paths if before[panel_id] != after[panel_id]]
    assert changed == ["panel-003"]
    assert [result.status for result in results] == ["ok"]


def test_missing_model_error_lists_available_image_models(tmp_path):
    settings = load_settings(
        env={
            "COMIC_FACTORY_MODE": "live",
            "OPENAI_API_KEY": "sk-test-not-used",
            "COMIC_FACTORY_PROJECTS_DIR": str(tmp_path / "projects"),
        }
    )
    backend = ImageForgeBackend(settings)

    class Model:
        def __init__(self, identifier):
            self.id = identifier

    class Models:
        def list(self):
            return type(
                "Response",
                (),
                {
                    "data": [
                        Model("gpt-4o-mini"),
                        Model("gpt-image-2"),
                        Model("gpt-image-2.5-flare"),
                    ]
                },
            )()

    backend._client = type("Client", (), {"models": Models()})()
    message = backend._model_hint(
        "BadRequestError: The model 'gpt-image-1' does not exist."
    )
    assert "gpt-image-2" in message
    assert "COMIC_FACTORY_IMAGE_MODEL" in message
    assert "gpt-4o-mini" not in message


def test_manual_image_forge_adapter_builds_a_valid_job(tmp_path, monkeypatch):
    from comic_factory.imagegen.forge import _ForgeModules

    settings_path = tmp_path / "projects"
    settings = load_settings(
        env={
            "COMIC_FACTORY_MODE": "live",
            "OPENAI_API_KEY": "sk-test-not-used",
            "COMIC_FACTORY_PROJECTS_DIR": str(settings_path),
        }
    )
    assert forge_available(settings.image_forge_dir)
    backend = ImageForgeBackend(settings)
    captured = {}

    def fake_generate_one(client, job, *, dry_run, retries, backoff):
        captured["job"] = job
        job.out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (16, 16), (10, 20, 30)).save(job.out_path)
        return "ok", job

    monkeypatch.setattr(
        backend._modules["generate"], "generate_one", fake_generate_one
    )
    base = tmp_path / "base.png"
    Image.new("RGB", (16, 16), (200, 200, 200)).save(base)
    out = tmp_path / "out" / "panel-001.png"
    outcome = backend.generate(
        ImageRequest(
            prompt="A painted forest.",
            out_path=out,
            base_image=base,
            aspect="landscape",
        )
    )
    assert outcome.status == "ok" and out.exists()
    job = captured["job"]
    assert job.prompt == "A painted forest."
    assert job.base_path == base
    assert job.appearance["size"] == "1536x1024"
    assert job.appearance["model"] == settings.image_model
    assert job.appearance["format"] == "png"
    # Cached module identity proves the adapter reuses image-forge, not a copy.
    assert _ForgeModules.modules["generate"] is backend._modules["generate"]


def test_styles_do_not_invalidate_each_others_panel_cache(store):
    project, board, bible, style, specs, _anchor = build_case(store)
    backend = RecordingBackend()
    generator = ImageGenerator(backend)
    for style_key in ("style-a", "style-b"):
        generator.generate(
            specs,
            storyboard=board,
            bible=bible,
            style=style,
            store=store,
            project_id=project.id,
            style_key=style_key,
        )
    calls_after_both = len(backend.requests)
    results = generator.generate(
        specs,
        storyboard=board,
        bible=bible,
        style=style,
        store=store,
        project_id=project.id,
        style_key="style-a",
    )
    assert len(backend.requests) == calls_after_both
    assert all(result.status == "skipped" for result in results)
