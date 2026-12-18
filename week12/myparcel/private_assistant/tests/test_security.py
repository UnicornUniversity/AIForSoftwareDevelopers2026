from __future__ import annotations

from pathlib import Path

import pytest
from private_assistant.security import (
    UnsafePathError,
    iter_safe_files,
    resolve_within,
)


def test_resolve_within_rejects_traversal(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    with pytest.raises(UnsafePathError):
        resolve_within(root, "../outside.md")
    assert resolve_within(root, "contracts/a.md") == (root / "contracts" / "a.md")


def test_iter_safe_files_skips_disallowed_hidden_large_and_symlinks(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.mkdir()
    (root / "allowed.md").write_text("allowed", encoding="utf-8")
    (root / "notes.txt").write_text("allowed too", encoding="utf-8")
    (root / "script.py").write_text("print('no')", encoding="utf-8")
    (root / ".hidden.md").write_text("no", encoding="utf-8")
    (root / "big.csv").write_text("x" * 50, encoding="utf-8")
    hidden_dir = root / ".private"
    hidden_dir.mkdir()
    (hidden_dir / "x.md").write_text("no", encoding="utf-8")

    outside = tmp_path / "outside.md"
    outside.write_text("outside", encoding="utf-8")
    link = root / "link.md"
    try:
        link.symlink_to(outside)
        linked = True
    except OSError:
        linked = False

    files = iter_safe_files(root, max_file_bytes=20, max_files=20)
    names = {item.relative for item in files}
    assert names == {"allowed.md", "notes.txt"}
    if linked:
        assert "link.md" not in names


def test_iter_safe_files_returns_empty_for_missing_root(tmp_path: Path) -> None:
    assert iter_safe_files(tmp_path / "missing") == []
