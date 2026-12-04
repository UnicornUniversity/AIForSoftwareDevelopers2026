"""Project descriptor, approvals and the manifest written to disk."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from .common import Contract, IdStr, utcnow
from .creative import ComicConfiguration

WorkflowStage = Literal[
    "created",
    "input_analysis",
    "creative_approval",
    "story_production",
    "storyboard_approval",
    "image_production",
    "artwork_approval",
    "assembly",
    "complete",
    "failed",
    "blocked",
]

Checkpoint = Literal["creative", "storyboard", "artwork"]


class ComicSource(Contract):
    title: str = Field(min_length=1, max_length=200)
    text_path: str
    text_chars: int = Field(default=0, ge=0)
    brief: str = ""
    reference_paths: list[str] = Field(default_factory=list)


class Approval(Contract):
    id: IdStr
    checkpoint: Checkpoint
    decision: Literal["approved", "changes_requested", "pending"]
    feedback: str = ""
    revision: int = Field(default=0, ge=0)
    at: datetime = Field(default_factory=utcnow)


class ComicProject(Contract):
    id: IdStr
    title: str = Field(min_length=1, max_length=200)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    configuration: ComicConfiguration = Field(default_factory=ComicConfiguration)
    source: ComicSource
    stage: WorkflowStage = "created"
    status: Literal["active", "complete", "failed", "blocked"] = "active"
    approvals: list[Approval] = Field(default_factory=list)
    revision_count: dict[str, int] = Field(default_factory=dict)
    last_error: str | None = None

    def latest_approval(self, checkpoint: Checkpoint) -> Approval | None:
        for approval in reversed(self.approvals):
            if approval.checkpoint == checkpoint:
                return approval
        return None


class ProjectManifest(Contract):
    """Everything needed to reopen and audit a project."""

    project_id: IdStr
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    stage: WorkflowStage = "created"
    status: Literal["active", "complete", "failed", "blocked"] = "active"
    approvals: list[Approval] = Field(default_factory=list)
    artifact_versions: dict[str, int] = Field(default_factory=dict)
    artifact_hashes: dict[str, str] = Field(default_factory=dict)
    generation_metadata: list[dict[str, Any]] = Field(default_factory=list)
    models: dict[str, str] = Field(default_factory=dict)
    outstanding_errors: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
