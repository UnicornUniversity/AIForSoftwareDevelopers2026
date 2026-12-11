"""Construct the live or demo stack in one place.

Entry points call `build_services()`; tests pass their own fakes. The graph
receives the result and never reaches for a global.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Settings, load_settings
from .demo import demo_llm
from .imagegen.forge import ImageBackend, PlaceholderBackend, build_image_backend
from .llm.client import LLMClient, build_llm
from .progress import ProgressReporter
from .storage import ProjectStore


@dataclass
class Services:
    settings: Settings
    store: ProjectStore
    llm: LLMClient
    image_backend: ImageBackend
    progress: ProgressReporter | None = None


def build_services(
    settings: Settings | None = None,
    *,
    store: ProjectStore | None = None,
    llm: LLMClient | None = None,
    image_backend: ImageBackend | None = None,
    progress: ProgressReporter | None = None,
) -> Services:
    settings = settings or load_settings()
    store = store or ProjectStore(settings.projects_dir)
    if llm is None:
        llm = demo_llm() if settings.is_demo else build_llm(settings)
    if image_backend is None:
        image_backend = (
            PlaceholderBackend() if settings.is_demo else build_image_backend(settings)
        )
    return Services(
        settings=settings,
        store=store,
        llm=llm,
        image_backend=image_backend,
        progress=progress,
    )
