"""Read-only document loading with stable source/locator citations."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .security import iter_safe_files

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_MAX_PASSAGE_CHARS = 4000


@dataclass(frozen=True)
class Passage:
    source: str
    locator: str
    text: str
    kind: str


def kind_for(relative: str) -> str:
    normalized = relative.replace("\\", "/").casefold()
    if "/contracts/" in f"/{normalized}" or normalized.startswith("contracts/"):
        return "contract"
    if normalized.endswith("ledger.csv"):
        return "ledger"
    if normalized.endswith("invoices.csv"):
        return "invoice"
    if "payment-notices/" in normalized:
        return "notice"
    if "simulated-emails/" in normalized:
        return "correspondence"
    return "other"


def _clean(text: str, limit: int = _MAX_PASSAGE_CHARS) -> str:
    compact = "\n".join(line.rstrip() for line in text.strip().splitlines())
    return compact[:limit]


def _markdown_passages(
    source: str, text: str, kind: str
) -> list[Passage]:
    passages: list[Passage] = []
    heading = "top"
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            passages.append(
                Passage(
                    source=source,
                    locator=heading,
                    text=_clean(f"{heading}\n{body}" if heading != "top" else body),
                    kind=kind,
                )
            )

    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            flush()
            heading = match.group(2).strip()
            buffer = []
        else:
            buffer.append(line)
    flush()
    return passages


def _csv_passages(source: str, path: Path, kind: str) -> list[Passage]:
    passages: list[Passage] = []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row_number, row in enumerate(reader, start=2):
                if not any((value or "").strip() for value in row.values()):
                    continue
                identifier = (
                    row.get("entry_id")
                    or row.get("invoice_id")
                    or row.get("id")
                    or f"row {row_number}"
                )
                body = "; ".join(
                    f"{key}: {value}"
                    for key, value in row.items()
                    if key and value is not None and str(value).strip()
                )
                passages.append(
                    Passage(
                        source=source,
                        locator=identifier,
                        text=_clean(f"{identifier}\n{body}"),
                        kind=kind,
                    )
                )
    except (OSError, UnicodeDecodeError, csv.Error):
        return []
    return passages


def _json_passages(source: str, path: Path, kind: str) -> list[Passage]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return []

    messages = data.get("messages") if isinstance(data, dict) else None
    if isinstance(messages, list):
        passages: list[Passage] = []
        for index, message in enumerate(messages, start=1):
            if not isinstance(message, dict):
                continue
            identifier = str(message.get("id") or f"message {index}")
            body_parts = [
                f"id: {identifier}",
                f"thread: {message.get('thread_id', '')}",
                f"date: {message.get('date', '')}",
                f"direction: {message.get('direction', '')}",
                f"from: {message.get('from', '')}",
                f"to: {message.get('to', '')}",
                f"subject: {message.get('subject', '')}",
                f"body: {message.get('body', '')}",
            ]
            passages.append(
                Passage(
                    source=source,
                    locator=identifier,
                    text=_clean("\n".join(body_parts)),
                    kind=kind,
                )
            )
        return passages

    try:
        body = json.dumps(data, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return []
    return [Passage(source=source, locator="document", text=_clean(body), kind=kind)]


def _xlsx_passages(source: str, path: Path) -> list[Passage]:
    try:
        from openpyxl import load_workbook
    except ImportError:
        return []

    try:
        workbook = load_workbook(filename=path, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - unreadable workbook is skipped, never logged
        return []

    passages: list[Passage] = []
    try:
        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)
            header = next(rows, None)
            if header is None:
                continue
            header_values = [str(value) if value is not None else "" for value in header]
            for row_number, values in enumerate(rows, start=2):
                cells = [
                    f"{header_values[index]}: {value}"
                    for index, value in enumerate(values)
                    if value is not None and value != ""
                ]
                if not cells:
                    continue
                locator = f"{sheet.title}!row {row_number}"
                passages.append(
                    Passage(
                        source=source,
                        locator=locator,
                        text=_clean(f"{locator}\n" + "; ".join(cells)),
                        kind="spreadsheet",
                    )
                )
    finally:
        workbook.close()
    return passages


def load_passages(
    root: Path,
    *,
    max_file_bytes: int = 2_000_000,
    max_files: int = 500,
    max_passages: int = 3000,
) -> list[Passage]:
    """Load all allowed local documents into citation-bearing passages."""
    passages: list[Passage] = []
    for scanned in iter_safe_files(
        root, max_file_bytes=max_file_bytes, max_files=max_files
    ):
        suffix = scanned.path.suffix.casefold()
        kind = kind_for(scanned.relative)
        if suffix == ".md" or suffix == ".txt":
            try:
                text = scanned.path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if suffix == ".txt":
                passages.append(
                    Passage(
                        source=scanned.relative,
                        locator="text",
                        text=_clean(text),
                        kind=kind,
                    )
                )
            else:
                passages.extend(_markdown_passages(scanned.relative, text, kind))
        elif suffix == ".csv":
            passages.extend(_csv_passages(scanned.relative, scanned.path, kind))
        elif suffix == ".json":
            passages.extend(_json_passages(scanned.relative, scanned.path, kind))
        elif suffix == ".xlsx":
            passages.extend(_xlsx_passages(scanned.relative, scanned.path))
        if len(passages) >= max_passages:
            return passages[:max_passages]
    return passages


def read_text_within(root: Path, relative: str) -> str:
    """Read one allowed text file from the boundary (used by extractors)."""
    from .security import UnsafePathError, resolve_within

    candidate = root / relative
    if candidate.is_symlink():
        raise UnsafePathError("Symlinks are not read.")
    if any(part.startswith(".") for part in Path(relative).parts):
        raise UnsafePathError("Hidden paths are not read.")
    path = resolve_within(root, relative)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(relative)
    if path.suffix.casefold() not in {".md", ".txt"}:
        raise ValueError("Only Markdown and text files can be read as text.")
    return path.read_text(encoding="utf-8")
