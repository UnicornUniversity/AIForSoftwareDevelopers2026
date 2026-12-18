"""Filesystem boundary for the assistant.

Only regular files inside the explicitly configured data directory, with a safe
extension and size, are ever opened. Symlinks and hidden paths are skipped.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ALLOWED_EXTENSIONS = frozenset({".md", ".txt", ".csv", ".json", ".xlsx"})


class UnsafePathError(ValueError):
    """Raised when a requested path escapes the configured data directory."""


@dataclass(frozen=True)
class ScannedFile:
    path: Path
    relative: str
    size: int


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve_within(root: Path, candidate: str | Path) -> Path:
    """Resolve a candidate and require it to stay inside the data directory."""
    resolved_root = root.expanduser().resolve()
    resolved = (resolved_root / candidate).expanduser().resolve()
    if not is_relative_to(resolved, resolved_root):
        raise UnsafePathError("Path escapes the configured data directory.")
    return resolved


def _hidden(relative_parts: tuple[str, ...]) -> bool:
    return any(part.startswith(".") for part in relative_parts if part not in {".", ".."})


def iter_safe_files(
    root: Path,
    *,
    max_file_bytes: int = 2_000_000,
    max_files: int = 500,
) -> list[ScannedFile]:
    """Return allowed regular files, sorted, without following symlinks."""
    resolved_root = root.expanduser().resolve()
    if not resolved_root.exists() or not resolved_root.is_dir():
        return []

    found: list[ScannedFile] = []
    for current, dirnames, filenames in os.walk(resolved_root, followlinks=False):
        current_path = Path(current)
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".") and not (current_path / name).is_symlink()
        )
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            candidate = current_path / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            if candidate.suffix.casefold() not in ALLOWED_EXTENSIONS:
                continue
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue
            if not is_relative_to(resolved, resolved_root):
                continue
            relative_path = resolved.relative_to(resolved_root)
            if _hidden(relative_path.parts):
                continue
            try:
                size = resolved.stat().st_size
            except OSError:
                continue
            if size > max_file_bytes:
                continue
            found.append(
                ScannedFile(
                    path=resolved,
                    relative=relative_path.as_posix(),
                    size=size,
                )
            )
            if len(found) >= max_files:
                return found
    return found
