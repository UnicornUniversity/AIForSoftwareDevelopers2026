from __future__ import annotations

import pytest

from comic_factory.config import Settings, load_settings
from comic_factory.demo import demo_story
from comic_factory.services import build_services
from comic_factory.storage import ProjectStore


def offline_settings(tmp_path, **overrides) -> Settings:
    env = {
        "COMIC_FACTORY_MODE": "demo",
        "COMIC_FACTORY_PROJECTS_DIR": str(tmp_path / "projects"),
        "COMIC_FACTORY_DB": str(tmp_path / "projects" / "checkpoints.db"),
    }
    env.update(overrides)
    return load_settings(env=env)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return offline_settings(tmp_path)


@pytest.fixture
def store(settings) -> ProjectStore:
    project_store = ProjectStore(settings.projects_dir)
    project_store.ensure_root()
    return project_store


@pytest.fixture
def services(settings, store):
    return build_services(settings, store=store)


@pytest.fixture
def demo_project(store):
    from comic_factory.schemas import ComicConfiguration

    text, title = demo_story()
    return store.create_project(
        title=title,
        text=text,
        style_description=(
            "Warm watercolor storybook illustration, soft pencil outlines, "
            "muted forest greens and parchment cream, gentle diffused light."
        ),
        configuration=ComicConfiguration(target_pages=2),
    )
