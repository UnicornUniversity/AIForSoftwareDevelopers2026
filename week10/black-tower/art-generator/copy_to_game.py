"""Copy generated art from ./output/<category>/ into the game assets folder.

Game expects:
    game/public/assets/backdrops/<id>.png
    game/public/assets/enemies/<id>.png
    game/public/assets/items/<id>.png
    game/public/assets/spells/<id>.png
    game/public/assets/portraits/<id>.png     (from output/characters/)
    game/public/assets/ui/<id>.png

UI assets are authored on a square canvas with transparent margins, which
makes them awkward to use directly as CSS 9-slice borders. When the `ui`
category is published this script also writes browser-ready derivatives to
`game/public/assets/ui/_derived/`: each frame/panel/button/scroll cropped to
its opaque bounding box, plus a 32x32 sword cursor (browsers ignore larger
cursor images).

Usage (from this directory):
    python copy_to_game.py                     # copy everything in output/
    python copy_to_game.py --category enemies  # one category only
    python copy_to_game.py --dry-run           # list, don't copy
    python copy_to_game.py --no-overwrite      # skip files that already exist
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT_DIR = HERE / "output"
GAME_ASSETS = HERE.parent / "game" / "public" / "assets"

CATEGORIES = ["backdrops", "enemies", "items", "spells", "characters", "ui"]

# UI images used as CSS border-image sources: crop away the transparent
# padding left by normalize_sprite() so 9-slice borders line up with the art.
CROP_FOR_CSS = [
    "frame-main",
    "frame-portrait",
    "textbox-scroll",
    "button-choice",
    "button-choice-locked",
    "panel-combat",
    "panel-inventory",
    "panel-luck",
    "panel-spells",
    "panel-stats",
]
CURSOR_SOURCE = "cursor-sword"
CURSOR_SIZE = 32
CURSOR_INNER = 28

# Output folder -> game assets folder (differs for characters -> portraits).
GAME_SUBDIR = {
    "backdrops":  "backdrops",
    "enemies":    "enemies",
    "items":      "items",
    "spells":     "spells",
    "characters": "portraits",
    "ui":         "ui",
}


def _crop_to_content(im):
    """Trim fully transparent margins, keeping near-opaque pixels."""
    alpha = im.getchannel("A").point(lambda v: 255 if v > 10 else 0)
    box = alpha.getbbox()
    return im.crop(box) if box else im


def publish_ui_derivatives(ui_dir: Path, dry_run: bool) -> int:
    """Write cropped 9-slice sources and a browser-sized cursor next to the art."""
    try:
        from PIL import Image
    except ImportError:
        print("[SKIP] UI derivatives: Pillow not installed (pip install -r requirements.txt)")
        return 0

    out_dir = ui_dir / "_derived"
    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    for stem in CROP_FOR_CSS:
        src = ui_dir / f"{stem}.png"
        dst = out_dir / f"{stem}.png"
        if not src.exists():
            print(f"[SKIP] UI derivative: {src.name} missing")
            continue
        if dry_run:
            print(f"[DRY]  {src} -> {dst} (cropped)")
            written += 1
            continue
        with Image.open(src) as img:
            cropped = _crop_to_content(img.convert("RGBA"))
        cropped.save(dst, optimize=True)
        print(f"[CSS]  ui/_derived/{dst.name} ({cropped.width}x{cropped.height})")
        written += 1

    src = ui_dir / f"{CURSOR_SOURCE}.png"
    dst = out_dir / f"{CURSOR_SOURCE}-{CURSOR_SIZE}.png"
    if not src.exists():
        print(f"[SKIP] UI derivative: {src.name} missing")
    elif dry_run:
        print(f"[DRY]  {src} -> {dst} ({CURSOR_SIZE}x{CURSOR_SIZE})")
        written += 1
    else:
        with Image.open(src) as img:
            sword = _crop_to_content(img.convert("RGBA"))
        sword.thumbnail((CURSOR_INNER, CURSOR_INNER), Image.LANCZOS)
        canvas = Image.new("RGBA", (CURSOR_SIZE, CURSOR_SIZE), (0, 0, 0, 0))
        canvas.paste(
            sword,
            ((CURSOR_SIZE - sword.width) // 2, (CURSOR_SIZE - sword.height) // 2),
            sword,
        )
        canvas.save(dst, optimize=True)
        print(f"[CSS]  ui/_derived/{dst.name} ({CURSOR_SIZE}x{CURSOR_SIZE})")
        written += 1

    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Publish generated art into the game assets folder.")
    p.add_argument("--category", choices=CATEGORIES, action="append",
                   help="Restrict to one or more categories. Default: all.")
    p.add_argument("--dry-run", action="store_true", help="List what would be copied.")
    p.add_argument("--no-overwrite", action="store_true", help="Skip files that already exist in the target.")
    args = p.parse_args(argv)

    if not OUTPUT_DIR.exists():
        print(f"ERROR: {OUTPUT_DIR} does not exist. Run generate.py first.", file=sys.stderr)
        return 2
    if not GAME_ASSETS.exists():
        print(f"ERROR: {GAME_ASSETS} does not exist.", file=sys.stderr)
        return 2

    categories = args.category or CATEGORIES
    copied = skipped = missing = 0

    for cat in categories:
        src_dir = OUTPUT_DIR / cat
        dst_dir = GAME_ASSETS / GAME_SUBDIR[cat]
        if not src_dir.exists():
            print(f"[SKIP] no output for {cat}")
            missing += 1
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted(src_dir.glob("*.png")):
            dst = dst_dir / src.name
            if dst.exists() and args.no_overwrite:
                print(f"[KEEP] {cat}/{src.name} (already present)")
                skipped += 1
                continue
            if args.dry_run:
                print(f"[DRY]  {src} -> {dst}")
            else:
                shutil.copy2(src, dst)
                print(f"[CP]   {cat}/{src.name}")
            copied += 1

    css = 0
    if "ui" in categories and (OUTPUT_DIR / "ui").exists():
        print()
        css = publish_ui_derivatives(GAME_ASSETS / GAME_SUBDIR["ui"], args.dry_run)

    print(f"\nDone. copied={copied}  skipped={skipped}  ui_derived={css}  categories_missing={missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
