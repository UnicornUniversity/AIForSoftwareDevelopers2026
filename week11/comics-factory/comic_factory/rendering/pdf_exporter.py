"""Export rendered page PNGs as one multi-page PDF using Pillow.

No extra PDF engine is needed: the pages are already flat raster images, and
Pillow writes a valid PDF with a correct page size when given the DPI.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image


class ExportError(RuntimeError):
    """The PDF could not be written."""


def export_pdf(
    page_paths: list[str | Path],
    output_path: str | Path,
    *,
    dpi: int = 150,
) -> Path:
    if not page_paths:
        raise ExportError("there are no pages to export")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    images: list[Image.Image] = []
    try:
        for path in page_paths:
            path = Path(path)
            if not path.exists():
                raise ExportError(f"page image is missing: {path}")
            images.append(Image.open(path).convert("RGB"))
        first, rest = images[0], images[1:]
        first.save(
            output_path,
            "PDF",
            resolution=float(dpi),
            save_all=True,
            append_images=rest,
        )
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(f"PDF export failed: {exc}") from exc
    finally:
        for image in images:
            image.close()

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise ExportError(f"PDF export produced no file at {output_path}")
    return output_path
