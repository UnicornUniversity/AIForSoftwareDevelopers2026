"""Prompt version labels recorded in observability traces."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_PROMPT = "unversioned"


@dataclass(frozen=True)
class PromptVersion:
    """A named, explicitly versioned prompt."""

    name: str
    version: str

    def __post_init__(self) -> None:
        if not self.name.strip() or any(ch.isspace() for ch in self.name):
            raise ValueError("Prompt name must be a non-empty token without whitespace.")
        if not self.version.strip() or any(ch.isspace() for ch in self.version):
            raise ValueError("Prompt version must be a non-empty token without whitespace.")

    @property
    def label(self) -> str:
        return f"{self.name}@v{self.version}"


def prompt_label(name: str | None = None, version: str | int | None = None) -> str:
    """Build the label stored in a trace record.

    Callers may pass either a full label string, or a name and version.
    """
    if not name:
        return DEFAULT_PROMPT
    if version is None:
        return name.strip() or DEFAULT_PROMPT
    return PromptVersion(name=name, version=str(version)).label
