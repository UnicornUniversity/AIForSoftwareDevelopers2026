"""Read the original story from TXT, Markdown, DOCX or PDF.

The web UI accepts a pasted text as well; this module is only the file path.
Libraries are imported lazily so a missing optional dependency produces a clear
message instead of breaking app startup.
"""

from __future__ import annotations

from pathlib import Path

SUPPORTED_SUFFIXES = {".txt", ".text", ".md", ".markdown", ".docx", ".pdf"}


class InputError(RuntimeError):
    """The uploaded document could not be read."""


def _read_text_bytes(raw: bytes) -> str:
    # UTF-16 without a BOM decodes almost any even-length byte string into
    # gibberish, so only try it when the BOM says so.
    encodings = ["utf-8-sig"]
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings.append("utf-16")
    encodings.append("cp1252")
    for encoding in encodings:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InputError(
        "the text file is not UTF-8, UTF-16 or Windows-1252; re-save it as UTF-8"
    )


def _read_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise InputError(
            "reading .docx needs python-docx; install requirements.txt"
        ) from exc
    document = Document(str(path))
    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs]
    text = "\n\n".join(part for part in paragraphs if part)
    if not text:
        raise InputError(f"{path.name} contains no readable paragraphs")
    return text


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise InputError("reading .pdf needs pypdf; install requirements.txt") from exc
    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise InputError(f"cannot open PDF {path.name}: {exc}") from exc
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    text = "\n\n".join(part.strip() for part in pages if part.strip())
    if not text:
        raise InputError(
            f"{path.name} has no extractable text; it may be a scanned PDF. "
            "Paste the text instead."
        )
    return text


def read_document(path: str | Path) -> tuple[str, str]:
    """Return ``(text, title)`` for a story file."""
    path = Path(path)
    if not path.exists():
        raise InputError(f"file not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".docx":
        text = _read_docx(path)
    elif suffix == ".pdf":
        text = _read_pdf(path)
    elif suffix in SUPPORTED_SUFFIXES:
        text = _read_text_bytes(path.read_bytes())
    else:
        raise InputError(
            f"unsupported file type {suffix or '(none)'}; use "
            f"{', '.join(sorted(SUPPORTED_SUFFIXES))}"
        )
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise InputError(f"{path.name} is empty")
    title = path.stem.replace("_", " ").replace("-", " ").strip()
    return text, title.title() if title else "Untitled"
