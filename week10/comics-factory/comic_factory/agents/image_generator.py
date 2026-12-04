"""Agent 9 — Image Generation Agent.

An integration layer over the existing image module. It decides *what* to ask
for, resolves the character reference anchor, and records enough metadata to
skip work that has not changed. It never calls an image API directly.
"""

from __future__ import annotations

from pathlib import Path

from ..imagegen.forge import ImageBackend, ImageRequest
from ..schemas import (
    ImageGenerationResult,
    PanelImageSpecification,
    Storyboard,
    StyleSpecification,
    VisualBible,
)
from ..storage import ProjectStore, hash_file, hash_text


class ImageGenerator:
    role = "image_generator"

    def __init__(self, backend: ImageBackend, *, default_quality: str = "medium"):
        self.backend = backend
        self.default_quality = default_quality

    def generate(
        self,
        specifications: list[PanelImageSpecification],
        *,
        storyboard: Storyboard,
        bible: VisualBible,
        style: StyleSpecification,
        store: ProjectStore,
        project_id: str,
        panel_ids: list[str] | None = None,
        force: bool = False,
        dry_run: bool = False,
        quality: str | None = None,
    ) -> list[ImageGenerationResult]:
        spec_by_panel = {spec.panel_id: spec for spec in specifications}
        selected = [panel.id for panel in storyboard.ordered_panels()]
        if panel_ids is not None:
            unknown = sorted(set(panel_ids) - set(selected))
            if unknown:
                raise ValueError(f"unknown panel id(s): {unknown}")
            selected = [panel_id for panel_id in selected if panel_id in set(panel_ids)]

        quality = quality or self.default_quality
        style_hash = hash_text(style.model_dump_json())
        project_dir = store.project_dir(project_id)
        results: list[ImageGenerationResult] = []

        for panel_id in selected:
            spec = spec_by_panel.get(panel_id)
            if spec is None:
                results.append(
                    ImageGenerationResult(
                        panel_id=panel_id,
                        path="",
                        prompt_hash="",
                        status="failed",
                        error="no visual specification for this panel",
                    )
                )
                continue

            out_path = store.panel_image_path(project_id, panel_id)
            relative = out_path.relative_to(project_dir).as_posix()
            base_image = self._anchor(spec, project_dir, bible)
            spec_hash = hash_text(
                "\n".join(
                    [
                        spec.prompt,
                        spec.negative_prompt,
                        spec.size,
                        spec.aspect,
                    ]
                )
            )
            deps = {
                "spec": spec_hash,
                "style": style_hash,
                "model": self.backend.model,
                "size": spec.size,
                "quality": quality,
                "base": hash_file(base_image) if base_image else "none",
            }
            key = f"panel_image/{panel_id}"
            cached = (
                not force
                and store.dependency_matches(project_id, key, deps)
                and out_path.exists()
            )

            if cached:
                results.append(
                    ImageGenerationResult(
                        panel_id=panel_id,
                        path=relative,
                        model=self.backend.model,
                        size=spec.size,
                        quality=quality,
                        prompt_hash=spec_hash,
                        reference_hash=deps["base"],
                        status="skipped",
                    )
                )
                continue

            outcome = self.backend.generate(
                ImageRequest(
                    prompt=spec.prompt,
                    out_path=out_path,
                    base_image=base_image,
                    aspect=spec.aspect,
                    size=spec.size,
                    quality=quality,
                    dry_run=dry_run,
                )
            )
            if outcome.status == "ok":
                store.set_dependencies(project_id, key, deps, output=relative)

            result = ImageGenerationResult(
                panel_id=panel_id,
                path=relative,
                model=outcome.model,
                size=outcome.size,
                quality=outcome.quality,
                prompt_hash=spec_hash,
                reference_hash=deps["base"],
                status=outcome.status,
                attempt=outcome.attempt,
                duration_seconds=round(outcome.duration_seconds, 3),
                error=outcome.error,
            )
            results.append(result)
            store.record_generation(
                project_id,
                {
                    "kind": "panel_image",
                    "panel_id": panel_id,
                    "path": relative,
                    "status": outcome.status,
                    "model": outcome.model,
                    "size": outcome.size,
                    "quality": outcome.quality,
                    "duration_seconds": round(outcome.duration_seconds, 2),
                    "prompt_hash": spec_hash,
                    "reference_hash": deps["base"],
                    "base_reference": str(base_image) if base_image else None,
                    "error": outcome.error,
                    "forced": force,
                },
            )
        return results

    @staticmethod
    def _anchor(
        spec: PanelImageSpecification,
        project_dir: Path,
        bible: VisualBible,
    ) -> Path | None:
        """First usable canonical character portrait for this panel."""
        for character_id in spec.character_reference_ids:
            try:
                visual = bible.character(character_id)
            except KeyError:
                continue
            if not visual.canonical_reference:
                continue
            candidate = project_dir / visual.canonical_reference
            if candidate.exists():
                return candidate
        return None
