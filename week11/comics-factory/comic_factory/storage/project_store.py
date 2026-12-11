"""Project directories, versioned artifacts and the manifest.

Layout (per project)::

    projects/project_001/
        project.json              # ComicProject descriptor
        manifest.json             # stage, approvals, versions, models, errors
        deps.json                 # dependency hashes for caching
        versions/                 # every artifact version ever written
        source/                   # story text, brief, visual style description
        analysis/ creative/ storyboard/ layout/
        images/characters/ images/panels/
        pages/ output/

Current artifact files are always the latest; `versions/` keeps history so a
user can audit what changed between approvals. Writes are atomic (temp file
then replace), so an interrupted run never leaves half a JSON file.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Type, TypeVar

from pydantic import BaseModel, ValidationError

from ..schemas import (
    Approval,
    Checkpoint,
    ComicConfiguration,
    ComicProject,
    ComicSource,
    ProjectManifest,
    StyleSource,
    make_id,
)
from ..schemas.project import WorkflowStage
from ..styles import unique_keys

ModelT = TypeVar("ModelT", bound=BaseModel)


class StoreError(RuntimeError):
    """A project is missing or a stored file cannot be read."""


def hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_json(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hash_text(payload)


def hash_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    # On Windows a virus scanner or the indexing service can hold a short-lived
    # handle on the freshly written temp file, making the rename fail with
    # "Access is denied". Retry briefly before giving up.
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05 * (attempt + 1))


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ProjectStore:
    """Filesystem persistence for comic projects."""

    SECTION_DIRS = {
        "source": "source",
        "analysis": "analysis",
        "creative": "creative",
        "storyboard": "storyboard",
        "layout": "layout",
        "images": "images",
    }

    def __init__(self, root: str | Path):
        self.root = Path(root)

    # ------------------------------------------------------------------ create
    def ensure_root(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def list_projects(self) -> list[ComicProject]:
        if not self.root.exists():
            return []
        projects: list[ComicProject] = []
        for folder in sorted(self.root.iterdir()):
            project_file = folder / "project.json"
            if not project_file.is_file():
                continue
            try:
                projects.append(
                    ComicProject.model_validate_json(
                        project_file.read_text(encoding="utf-8")
                    )
                )
            except (OSError, ValidationError):
                continue
        projects.sort(key=lambda project: project.created_at, reverse=True)
        return projects

    def next_project_id(self) -> str:
        highest = 0
        if self.root.exists():
            for folder in self.root.iterdir():
                match = re.fullmatch(r"project-(\d+)", folder.name)
                if match:
                    highest = max(highest, int(match.group(1)))
        return f"project-{highest + 1:03d}"

    def create_project(
        self,
        *,
        title: str,
        text: str,
        brief: str = "",
        style_description: str = "",
        style_sources: list[StyleSource] | None = None,
        configuration: ComicConfiguration | None = None,
    ) -> ComicProject:
        text = text.strip()
        if not text:
            raise StoreError("the original story text is required and cannot be empty")
        self.ensure_root()
        project_id = self.next_project_id()
        folder = self.root / project_id
        for name in ("source", "source/styles", "analysis", "creative",
                     "storyboard", "layout", "images/characters",
                     "images/backgrounds", "images/panels", "pages",
                     "output/comics", "versions"):
            (folder / name).mkdir(parents=True, exist_ok=True)

        (folder / "source" / "original_story.txt").write_text(text, encoding="utf-8")
        (folder / "source" / "creative_brief.json").write_text(
            json.dumps({"brief": brief}, indent=2), encoding="utf-8"
        )
        style_description = style_description.strip()
        sources = unique_keys(list(style_sources or []))
        if sources and not style_description:
            style_description = sources[0].description.strip()
        (folder / "source" / "visual_style.txt").write_text(
            style_description, encoding="utf-8"
        )
        if sources:
            (folder / "source" / "styles.json").write_text(
                json.dumps(
                    [item.model_dump(mode="json") for item in sources],
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            for item in sources:
                (folder / "source" / "styles" / f"{item.key}.md").write_text(
                    item.description, encoding="utf-8"
                )

        project = ComicProject(
            id=project_id,
            title=title.strip() or "Untitled comic",
            configuration=configuration or ComicConfiguration(),
            source=ComicSource(
                title=title.strip() or "Untitled comic",
                text_path="source/original_story.txt",
                text_chars=len(text),
                brief=brief,
                style_description=style_description,
                style_sources=sources,
            ),
            stage="created",
        )
        self.save_project(project)
        self.save_manifest(
            ProjectManifest(
                project_id=project.id,
                stage=project.stage,
                notes=["Project created"],
            )
        )
        return project

    # -------------------------------------------------------------------- load
    def project_dir(self, project_id: str) -> Path:
        folder = self.root / project_id
        if not folder.is_dir():
            raise StoreError(f"unknown project: {project_id}")
        return folder

    def path(self, project_id: str, *parts: str) -> Path:
        return self.project_dir(project_id).joinpath(*parts)

    def load_project(self, project_id: str) -> ComicProject:
        project_file = self.project_dir(project_id) / "project.json"
        if not project_file.exists():
            raise StoreError(f"{project_id}: project.json is missing")
        return ComicProject.model_validate_json(
            project_file.read_text(encoding="utf-8")
        )

    def save_project(self, project: ComicProject) -> ComicProject:
        project.updated_at = _now()
        _atomic_write(
            self.project_dir(project.id) / "project.json",
            project.model_dump_json(indent=2).encode("utf-8"),
        )
        return project

    def load_manifest(self, project_id: str) -> ProjectManifest:
        path = self.project_dir(project_id) / "manifest.json"
        if not path.exists():
            return ProjectManifest(project_id=project_id)
        return ProjectManifest.model_validate_json(path.read_text(encoding="utf-8"))

    def save_manifest(self, manifest: ProjectManifest) -> ProjectManifest:
        manifest.updated_at = _now()
        _atomic_write(
            self.project_dir(manifest.project_id) / "manifest.json",
            manifest.model_dump_json(indent=2).encode("utf-8"),
        )
        return manifest

    def read_text(self, project_id: str, relative: str) -> str:
        path = self.path(project_id, relative)
        if not path.exists():
            raise StoreError(f"{project_id}: missing {relative}")
        return path.read_text(encoding="utf-8")

    # --------------------------------------------------------------- artifacts
    @staticmethod
    def artifact_key(section: str, name: str) -> str:
        return f"{section}/{name}"

    def artifact_path(self, project_id: str, section: str, name: str) -> Path:
        return self.path(project_id, section, f"{name}.json")

    def save_artifact(
        self,
        project_id: str,
        section: str,
        name: str,
        model: BaseModel,
        *,
        deps: dict[str, str] | None = None,
    ) -> int:
        """Write the current artifact plus an immutable version copy."""
        key = self.artifact_key(section, name)
        data = model.model_dump(mode="json")
        payload = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")

        manifest = self.load_manifest(project_id)
        version = manifest.artifact_versions.get(key, 0) + 1
        manifest.artifact_versions[key] = version

        current = self.artifact_path(project_id, section, name)
        _atomic_write(current, payload)

        versions_dir = self.path(project_id, "versions")
        version_file = versions_dir / f"{section}__{name}.v{version:03d}.json"
        _atomic_write(version_file, payload)

        digest = hash_json(data)
        manifest.artifact_hashes[key] = digest
        self.save_manifest(manifest)
        if deps is not None:
            self.set_dependencies(project_id, key, deps)
        return version

    def load_artifact(
        self, project_id: str, section: str, name: str, schema: Type[ModelT]
    ) -> ModelT | None:
        path = self.artifact_path(project_id, section, name)
        if not path.exists():
            return None
        try:
            return schema.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError as exc:
            raise StoreError(f"{project_id}: {section}/{name}.json is invalid: {exc}") from exc

    def artifact_hash(self, project_id: str, section: str, name: str) -> str | None:
        path = self.artifact_path(project_id, section, name)
        if not path.exists():
            return None
        return hash_file(path)

    # ------------------------------------------------------------- dependencies
    def _deps_file(self, project_id: str) -> Path:
        return self.path(project_id, "deps.json")

    def _load_deps(self, project_id: str) -> dict[str, Any]:
        path = self._deps_file(project_id)
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def set_dependencies(
        self,
        project_id: str,
        key: str,
        deps: dict[str, str],
        *,
        output: str | None = None,
    ) -> None:
        data = self._load_deps(project_id)
        data[key] = {"deps": dict(deps), "output": output, "at": _now().isoformat()}
        _atomic_write(
            self._deps_file(project_id),
            json.dumps(data, indent=2, sort_keys=True).encode("utf-8"),
        )

    def dependencies(self, project_id: str, key: str) -> dict[str, Any]:
        return self._load_deps(project_id).get(key, {})

    def dependency_matches(
        self, project_id: str, key: str, deps: dict[str, str]
    ) -> bool:
        """True when the recorded deps equal `deps` and the output still exists."""
        record = self.dependencies(project_id, key)
        if not record:
            return False
        if record.get("deps") != deps:
            return False
        output = record.get("output")
        if output and not self.path(project_id, output).exists():
            return False
        return True

    # ------------------------------------------------------------------ status
    def update_project(
        self,
        project_id: str,
        *,
        stage: WorkflowStage | None = None,
        status: str | None = None,
        last_error: str | None = None,
    ) -> ComicProject:
        project = self.load_project(project_id)
        if stage is not None:
            project.stage = stage
        if status is not None:
            project.status = status  # type: ignore[assignment]
        project.last_error = last_error
        self.save_project(project)
        manifest = self.load_manifest(project_id)
        if stage is not None:
            manifest.stage = stage
        if status is not None:
            manifest.status = status  # type: ignore[assignment]
        self.save_manifest(manifest)
        return project

    def record_approval(
        self,
        project_id: str,
        checkpoint: Checkpoint,
        decision: str,
        feedback: str = "",
        revision: int = 0,
    ) -> Approval:
        project = self.load_project(project_id)
        number = len(
            [a for a in project.approvals if a.checkpoint == checkpoint]
        ) + 1
        approval = Approval(
            id=make_id(f"approval_{checkpoint}", number),
            checkpoint=checkpoint,
            decision=decision,  # type: ignore[arg-type]
            feedback=feedback,
            revision=revision,
        )
        project.approvals.append(approval)
        if decision == "changes_requested":
            project.revision_count[checkpoint] = revision + 1
        self.save_project(project)
        manifest = self.load_manifest(project_id)
        manifest.approvals.append(approval)
        self.save_manifest(manifest)
        return approval

    def record_generation(self, project_id: str, metadata: dict[str, Any]) -> None:
        manifest = self.load_manifest(project_id)
        manifest.generation_metadata.append(dict(metadata))
        # Keep the manifest readable after long runs.
        manifest.generation_metadata = manifest.generation_metadata[-500:]
        self.save_manifest(manifest)

    def record_models(self, project_id: str, models: dict[str, str]) -> None:
        manifest = self.load_manifest(project_id)
        manifest.models.update({k: v for k, v in models.items() if v})
        self.save_manifest(manifest)

    def record_error(self, project_id: str, message: str) -> None:
        manifest = self.load_manifest(project_id)
        manifest.outstanding_errors.append(message)
        manifest.status = "failed"
        self.save_manifest(manifest)

    def clear_errors(self, project_id: str) -> None:
        manifest = self.load_manifest(project_id)
        manifest.outstanding_errors.clear()
        manifest.status = "active"
        self.save_manifest(manifest)

    def note(self, project_id: str, message: str) -> None:
        manifest = self.load_manifest(project_id)
        manifest.notes.append(message)
        self.save_manifest(manifest)

    # ------------------------------------------------------------- file helpers
    def character_image_path(
        self, project_id: str, character_id: str, style_key: str | None = None
    ) -> Path:
        if style_key:
            return self.path(
                project_id, "images", "characters", style_key, f"{character_id}.png"
            )
        return self.path(project_id, "images", "characters", f"{character_id}.png")

    def background_image_path(
        self, project_id: str, location_id: str, style_key: str | None = None
    ) -> Path:
        if style_key:
            return self.path(
                project_id, "images", "backgrounds", style_key, f"{location_id}.png"
            )
        return self.path(
            project_id, "images", "backgrounds", f"{location_id}.png"
        )

    def panel_image_path(
        self, project_id: str, panel_id: str, style_key: str | None = None
    ) -> Path:
        if style_key:
            return self.path(
                project_id, "images", "panels", style_key, f"{panel_id}.png"
            )
        return self.path(project_id, "images", "panels", f"{panel_id}.png")

    def page_path(
        self, project_id: str, page_number: int, style_key: str | None = None
    ) -> Path:
        if style_key:
            return self.path(
                project_id, "pages", style_key, f"page_{page_number:03d}.png"
            )
        return self.path(project_id, "pages", f"page_{page_number:03d}.png")

    def pdf_path(self, project_id: str, style_key: str | None = None) -> Path:
        if style_key:
            return self.path(project_id, "output", "comics", f"{style_key}.pdf")
        return self.path(project_id, "output", "comic.pdf")
