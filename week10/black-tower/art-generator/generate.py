"""Black Tower art generator — gpt-image-1.

Parses the art/*.md lists to extract asset IDs, then generates PNGs for each
ID via the OpenAI Image Generation API. Supports draft (low) and final
(medium/high) quality, a per-run cap for sampling, and per-asset prompt
overrides.

Usage examples (from this directory):

    python generate.py                              # full run, all categories, medium quality
    python generate.py --quality low                # drafts
    python generate.py --limit 3                    # 3 pictures total across categories
    python generate.py --category enemies           # one category
    python generate.py --category enemies --limit 3 # 3 enemy drafts
    python generate.py --id ORC                     # one asset
    python generate.py --dry-run                    # print prompts, no API calls
    python generate.py --force                      # regenerate existing files

Outputs land under ./output/<category>/<ID>.png. Use copy_to_game.py to
publish them into game/public/assets/.
"""
from __future__ import annotations

import argparse
import base64
import io
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterable

import yaml
from dotenv import load_dotenv
from openai import OpenAI

HERE = Path(__file__).resolve().parent
ART_DIR = HERE.parent / "art"
OUTPUT_DIR = HERE / "output"
OVERRIDES_FILE = HERE / "overrides.yaml"

# Human-facing documentation lives in art/GAME_ART_STYLE.md, but it is NOT sent
# to the model: gpt-image-1 dilutes a 2,400-token essay and latches onto its
# material/negative-phrasing lists, which produced carved-wood figurines. Image
# calls get this compact positive brief instead. Keep it positive-only: naming a
# medium you want to avoid ("no sculpture", "not 3D") makes the model draw it.
STYLE_BRIEF = (
    "Traditional fantasy oil painting from a 1980s role-playing game book: a "
    "classic hand-painted 2D illustration, realistic anatomy, strong readable "
    "silhouette, warm earthy palette, dramatic natural light, detailed medieval "
    "clothing and equipment."
)

# Used when an asset is generated from a reference image (palette swaps).
EDIT_PREAMBLE = (
    "Redraw the character in the reference image as '{name}': identical pose, "
    "proportions, silhouette and painted illustration style. Change only the "
    "palette, clothing colours and surface tones so it reads as a distinct "
    "individual of the same kind. Keep the entire character visible from head "
    "to toe, uncropped, with the same facing direction, isolated on a flat "
    "solid pure white background (#FFFFFF): no texture, no text, no scenery, "
    "no ground shadow."
)

# Category -> (size, background, filename-casing)
# gpt-image-1 sizes: 1024x1024, 1024x1536, 1536x1024.
#
# `key_backdrop` generates on an opaque flat light background and keys it out
# afterwards. The API's native transparent mode renders noticeably coarser,
# figurine-like art; opaque output plus a local key keeps the painted style.
CATEGORY_SPEC = {
    "enemies":    {"size": "1024x1536", "background": "opaque", "key_backdrop": True, "key_mode": "global", "normalize": True, "case": "upper", "hyphen": "underscore"},
    "items":      {"size": "1024x1024", "background": "opaque", "key_backdrop": True, "key_mode": "global", "normalize": True, "case": "lower", "hyphen": "underscore"},
    "spells":     {"size": "1024x1024", "background": "opaque", "key_backdrop": True, "key_mode": "global", "normalize": True, "case": "lower", "hyphen": "underscore"},
    "characters": {"size": "1024x1536", "background": "opaque", "key_backdrop": True, "key_mode": "border", "normalize": False, "case": "lower", "hyphen": "underscore"},
    "backdrops":  {"size": "1536x1024", "background": "opaque",      "case": "lower", "hyphen": "keep"},
    "ui":         {"size": "1024x1024", "background": "opaque", "key_backdrop": True, "key_mode": "global", "normalize": True, "case": "lower", "hyphen": "keep"},
}

CATEGORY_SOURCE = {
    "enemies":    "enemies.md",
    "items":      "items.md",
    "spells":     "spells.md",
    "characters": "characters.md",
    "backdrops":  "backdrops.md",
    "ui":         "ui.md",
}

# Short per-category subject framing added to the style guide.
CATEGORY_FRAMING = {
    "enemies": (
        "Subject: one enemy creature from a classic fantasy gamebook: the "
        "{name}. Full-body wide shot, zoomed out: the whole subject, including "
        "limbs and feet, is fully inside the image, with empty background "
        "above and below, no cropping. Three-quarter view, body angled toward "
        "the viewer, facing the left edge of the image, calm combat-ready "
        "stance. Limbs are clearly defined; if it carries a weapon, it grips it "
        "firmly. Isolated on a flat solid pure white "
        "background (#FFFFFF): no texture, no scenery, no ground, no shadow, no "
        "text, no letters, no frame. Humanoid enemies are human; creatures "
        "named after animals have that animal's natural form."
    ),
    "items": (
        "Subject: a single inventory item icon of '{name}'. The object is centered, "
        "shown at a slight three-quarter angle, on a flat solid pure white "
        "background (#FFFFFF), readable silhouette for a 48x48 pixel icon, no "
        "texture, no text, no scenery."
    ),
    "spells": (
        "Subject: a single spell icon representing '{name}'. Iconic magical symbol "
        "or focused magical effect, centered, on a flat solid pure white "
        "background (#FFFFFF), readable at a 48x48 pixel size, no texture, no "
        "text, no character."
    ),
    "characters": (
        "Subject: a head-and-shoulders portrait of the story character {name} "
        "from a classic fantasy gamebook. Facing the viewer, dignified pose, "
        "centered, on a plain empty warm cream background, no texture, no text, "
        "no scenery."
    ),
    "backdrops": (
        "Subject: a wide first-person landscape backdrop of '{name}'. No characters, "
        "no visible player, no UI, no text. Full-bleed scene with clear foreground, "
        "middle ground, and background. Painterly classic fantasy illustration."
    ),
    "ui": (
        "Subject: a user-interface asset for '{name}' in a classic fantasy game. "
        "Flat solid pure white background (#FFFFFF), centered, no texture, no "
        "text, no scenery."
    ),
}


# ---------- parsing art/*.md ----------

ID_LINE = re.compile(r"^\|\s*([^|]+?)\s*\|")


def _normalize_filename(raw_id: str, case: str, hyphen: str = "keep") -> str:
    """Convert an ID from the markdown list into its asset filename stem."""
    s = raw_id.strip()
    s = re.sub(r"\s+", "_", s)
    if hyphen == "underscore":
        s = s.replace("-", "_")
    if case == "upper":
        s = s.upper()
    else:
        s = s.lower()
    s = re.sub(r"[^A-Za-z0-9_\-]", "", s)
    return s


def _expand_id_range(raw: str) -> list[str]:
    """Expand a table cell like "`dice-face-1` through `dice-face-6`"."""
    parts = re.split(r"`?\s*through\s*`?", raw, maxsplit=1)
    if len(parts) != 2:
        return [raw]
    a = parts[0].strip().strip("`").strip()
    b = parts[1].strip().strip("`").strip()
    ma = re.match(r"^(.*?)(\d+)$", a)
    mb = re.match(r"^(.*?)(\d+)$", b)
    if not (ma and mb) or ma.group(1) != mb.group(1):
        return [raw]
    lo, hi = int(ma.group(2)), int(mb.group(2))
    if hi < lo or hi - lo > 20:
        return [raw]
    width = len(ma.group(2)) if ma.group(2).startswith("0") else 0
    return [f"{ma.group(1)}{str(n).zfill(width)}" for n in range(lo, hi + 1)]


def parse_ids(md_path: Path, case: str, hyphen: str = "keep") -> list[tuple[str, str]]:
    """Return [(raw_id, filename_stem), ...] parsed from a markdown table."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    header_seen = False
    for line in md_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            header_seen = False
            continue
        if set(stripped.replace("|", "").strip()) <= set("- :"):
            header_seen = True
            continue
        if not header_seen:
            continue
        m = ID_LINE.match(stripped)
        if not m:
            continue
        raw = m.group(1).strip().strip("`").strip()
        if not raw or raw.lower() in {"id", "name"}:
            continue
        for raw_id in _expand_id_range(raw):
            stem = _normalize_filename(raw_id, case, hyphen)
            if not stem or stem in seen:
                continue
            seen.add(stem)
            out.append((raw_id, stem))
    return out


# ---------- prompt building ----------

def load_overrides() -> dict:
    if not OVERRIDES_FILE.exists():
        return {}
    with OVERRIDES_FILE.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def _asset_override(category: str, raw_id: str, overrides: dict) -> dict:
    cat_over = (overrides.get(category) or {})
    asset_over = cat_over.get(raw_id) or {}
    if isinstance(asset_over, str):
        asset_over = {"prompt": asset_over}
    return asset_over


UI_ICON_SUBJECT = {
    "coin": "a single gold coin",
    "food": "a loaf of bread and a piece of meat",
    "flask": "a glass flask of liquid",
    "skull": "a human skull",
    "victory": "a laurel wreath",
    "heart": "a heart",
    "sword": "a sword",
    "smile": "a smiling face",
}


def _ui_framing(raw_id: str) -> str:
    """Describe common UI element families instead of leaving the model to guess.

    Bare IDs like `icon-coin` or `button-choice` are not self-describing: with
    only the style brief the model tends to paint a character illustration.
    """
    rid = raw_id.strip().lower()
    bg = ("isolated on a flat solid pure white background (#FFFFFF), no text, "
          "no letters, no scenery.")
    if rid.startswith("icon-"):
        subject = UI_ICON_SUBJECT.get(rid[5:], rid[5:].replace("-", " "))
        return (f"Subject: a single painted game icon of {subject}, centered, "
                f"readable silhouette at 32x32 pixels, {bg}")
    if rid.startswith("button-"):
        return ("Subject: a wide horizontal ornamental menu button for a classic "
                "fantasy game: carved dark wood with a brass border, empty center "
                f"for a label, shown straight-on, {bg}")
    if rid.startswith("panel-"):
        return ("Subject: a large empty rectangular panel background for a classic "
                "fantasy game interface: dark carved wood frame around a tan "
                f"parchment center, shown straight-on, {bg}")
    if rid.startswith("dice-face-"):
        n = rid.rsplit("-", 1)[-1]
        return (f"Subject: a single six-sided die face showing {n} dark pips on "
                f"an ivory die, the face straight-on and centered, {bg}")
    if rid.startswith("cursor-"):
        return ("Subject: a small mouse-cursor icon shaped like a sword, pointing "
                f"diagonally up-left, {bg}")
    if rid.startswith("textbox-"):
        return ("Subject: a wide horizontal parchment text panel with rolled "
                f"edges and an empty writing area, shown straight-on, {bg}")
    if rid.startswith("frame-"):
        return ("Subject: an ornamental rectangular border frame with an empty "
                f"center, carved dark wood and brass, shown straight-on, {bg}")
    return CATEGORY_FRAMING["ui"].format(name=rid)


def build_prompt(category: str, raw_id: str, overrides: dict) -> str:
    asset_over = _asset_override(category, raw_id, overrides)
    if asset_over.get("prompt"):
        return asset_over["prompt"].strip()

    if category == "ui":
        framing = _ui_framing(raw_id)
    else:
        framing = CATEGORY_FRAMING[category].format(name=raw_id.lower())
    extra = (asset_over.get("extra") or "").strip()

    parts = [STYLE_BRIEF, framing]
    if extra:
        parts += [extra]
    return "\n\n".join(parts)


def build_edit_prompt(category: str, raw_id: str, overrides: dict) -> str:
    """Prompt for a palette-swap edit against a base sprite."""
    asset_over = _asset_override(category, raw_id, overrides)
    if asset_over.get("prompt"):
        return asset_over["prompt"].strip()

    extra = (asset_over.get("edit_extra") or asset_over.get("extra") or "").strip()
    parts = [STYLE_BRIEF, EDIT_PREAMBLE.format(name=raw_id.lower())]
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)


# ---------- generation ----------

def _estimate_backdrop(border: "np.ndarray") -> float | None:
    """Return the dominant flat colour along the image border.

    Backgrounds range from pure white to warm cream and saturated gold, so the
    old "only light pixels" heuristic missed whole families of outputs. Instead,
    bucket the border colours and take the most common bucket: a flat backdrop
    is by far the largest uniform region along the border, whatever its hue.
    Returns None when no colour dominates (e.g. a full-bleed painting), which
    means the image should be left opaque.
    """
    import numpy as np

    keys = (border // 16).astype(np.int32)
    keys = keys[:, 0] * 256 + keys[:, 1] * 16 + keys[:, 2]
    values, counts = np.unique(keys, return_counts=True)
    if len(values) == 0:
        return None
    winner = values[counts.argmax()]
    share = counts.max() / len(keys)
    if share < 0.08:
        return None
    return np.median(border[keys == winner], axis=0)


def _border_connected(mask: "Image.Image") -> "Image.Image":
    """Keep only mask regions reachable from the image border."""
    from PIL import ImageDraw

    m = mask.copy()
    w, h = m.size
    seeds = [(x, 0) for x in range(0, w, 16)]
    seeds += [(x, h - 1) for x in range(0, w, 16)]
    seeds += [(0, y) for y in range(0, h, 16)]
    seeds += [(w - 1, y) for y in range(0, h, 16)]
    for xy in seeds:
        if m.getpixel(xy) == 255:
            ImageDraw.floodfill(m, xy, 128)
    return m.point(lambda v: 255 if v == 128 else 0)


def key_out_backdrop(png_bytes: bytes, threshold: float = 70.0, mode: str = "global") -> bytes:
    """Replace the flat backdrop with transparency.

    The backdrop colour is estimated from the image border (the most common
    colour bucket), so white, cream and saturated backdrops all work. Pixels
    within `threshold` RGB distance of that colour are background candidates.

    mode="global" removes every candidate region (including cream trapped
    between the legs), with a small morphological open so eye whites and blade
    glints are not punched out. mode="border" keeps only candidates connected to
    the image border, which preserves pale subjects (skin, hair, clothing) that
    happen to sit close to the backdrop colour.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)

    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]], axis=0)
    bg = _estimate_backdrop(border)
    if bg is None:
        return png_bytes  # no flat backdrop detected
    dist = np.sqrt(((arr - bg) ** 2).sum(axis=2))

    def candidates(t: float) -> "Image.Image":
        # .copy() matters: Image.fromarray returns a read-only image and
        # ImageDraw.floodfill silently does nothing on one (it raises no
        # error, it just no-ops), which left border-mode images fully opaque.
        return Image.fromarray(((dist < t) * 255).astype(np.uint8), "L").copy()

    if mode == "border":
        mask = _border_connected(candidates(threshold))
    else:
        mask = candidates(threshold).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))

    alpha = mask.point(lambda v: 255 - v)
    # Erode one pixel, then feather: removes the light halo along antialiased
    # edges where character pixels were blended with the backdrop.
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.5))
    im.putalpha(alpha)

    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def normalize_sprite(png_bytes: bytes, canvas: int = 1024, fill: float = 0.9) -> bytes:
    """Crop a keyed sprite to its content and center it on a square canvas.

    Normalizing every enemy through the same fit gives the runtime a consistent
    scale and margin regardless of how large the model drew the figure.
    """
    from PIL import Image

    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    solid = im.getchannel("A").point(lambda v: 255 if v > 8 else 0)
    bbox = solid.getbbox()
    if bbox:
        im = im.crop(bbox)

    target = int(canvas * fill)
    scale = min(target / im.width, target / im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))),
                   Image.LANCZOS)

    out = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    out.alpha_composite(im, ((canvas - im.width) // 2, (canvas - im.height) // 2))

    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def generate_one(
    client: OpenAI,
    *,
    category: str,
    raw_id: str,
    stem: str,
    prompt: str,
    quality: str,
    out_path: Path,
    dry_run: bool,
    base_path: Path | None = None,
    retries: int = 3,
) -> tuple[str, str, Path, str]:
    spec = CATEGORY_SPEC[category]
    if base_path is not None and not base_path.exists():
        print(f"[FAIL] {category}/{stem}: base image missing: {base_path}", file=sys.stderr)
        return (category, stem, out_path, "fail")

    if dry_run:
        preview = prompt.splitlines()
        head = "\n    ".join(preview[:4])
        source = f" EDIT base={base_path.name}" if base_path else ""
        print(f"[DRY] {category}/{stem}.png{source}  size={spec['size']}  "
              f"bg={spec['background']}  q={quality}")
        print(f"    {head}\n    ...")
        return (category, stem, out_path, "dry")

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            if base_path is not None:
                with base_path.open("rb") as ref:
                    resp = client.images.edit(
                        model="gpt-image-1",
                        image=ref,
                        prompt=prompt,
                        size=spec["size"],
                        quality=quality,
                        background=spec["background"],
                        n=1,
                    )
            else:
                resp = client.images.generate(
                    model="gpt-image-1",
                    prompt=prompt,
                    size=spec["size"],
                    quality=quality,
                    background=spec["background"],
                    n=1,
                )
            b64 = resp.data[0].b64_json
            png = base64.b64decode(b64)
            if spec.get("key_backdrop"):
                png = key_out_backdrop(png, mode=spec.get("key_mode", "global"))
                if spec.get("normalize"):
                    png = normalize_sprite(png)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(png)
            print(f"[OK]  {category}/{stem}.png  ({len(png) // 1024} KB, attempt {attempt})")
            return (category, stem, out_path, "ok")
        except Exception as e:  # retry on anything transient
            last_err = e
            backoff = 2 ** attempt
            print(f"[WARN] {category}/{stem}: {e!r} — retry in {backoff}s", file=sys.stderr)
            time.sleep(backoff)
    print(f"[FAIL] {category}/{stem}: {last_err!r}", file=sys.stderr)
    return (category, stem, out_path, "fail")


def collect_jobs(
    categories: list[str],
    only_id: str | None,
    overrides: dict,
    force: bool,
) -> list[dict]:
    jobs: list[dict] = []
    for cat in categories:
        spec = CATEGORY_SPEC[cat]
        md = ART_DIR / CATEGORY_SOURCE[cat]
        if not md.exists():
            print(f"[SKIP] no source list: {md}", file=sys.stderr)
            continue
        for raw_id, stem in parse_ids(md, spec["case"], spec["hyphen"]):
            if only_id and only_id not in {raw_id, stem}:
                continue
            out_path = OUTPUT_DIR / cat / f"{stem}.png"
            if out_path.exists() and not force:
                continue

            asset_over = _asset_override(cat, raw_id, overrides)
            base_raw = asset_over.get("base")
            base_path = None
            if base_raw:
                base_stem = _normalize_filename(str(base_raw), spec["case"], spec["hyphen"])
                base_path = OUTPUT_DIR / cat / f"{base_stem}.png"
                prompt = build_edit_prompt(cat, raw_id, overrides)
            else:
                prompt = build_prompt(cat, raw_id, overrides)

            jobs.append({
                "category": cat,
                "raw_id": raw_id,
                "stem": stem,
                "out_path": out_path,
                "prompt": prompt,
                "base_path": base_path,
            })
    return jobs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Generate Black Tower art via gpt-image-1.")
    p.add_argument("--category", choices=list(CATEGORY_SPEC.keys()), action="append",
                   help="Restrict to one or more categories (repeatable). Default: all.")
    p.add_argument("--id", dest="only_id",
                   help="Generate a single asset by its raw ID or filename stem.")
    p.add_argument("--quality", choices=["low", "medium", "high"], default="medium",
                   help="gpt-image-1 quality. Use 'low' for drafting.")
    p.add_argument("--limit", type=int, default=None,
                   help="Max number of images to generate this run. Omit for full scope.")
    p.add_argument("--concurrency", type=int, default=3,
                   help="Parallel API requests. Default 3.")
    p.add_argument("--force", action="store_true",
                   help="Regenerate even if the output file already exists.")
    p.add_argument("--dry-run", action="store_true",
                   help="Print what would be generated and skip API calls.")
    args = p.parse_args(argv)

    load_dotenv(HERE / ".env")
    if not args.dry_run and not os.environ.get("OPENAI_API_KEY"):
        print("ERROR: OPENAI_API_KEY not set. Copy .env.example to .env and fill it in.",
              file=sys.stderr)
        return 2

    categories = args.category or list(CATEGORY_SPEC.keys())
    overrides = load_overrides()

    jobs = collect_jobs(categories, args.only_id, overrides, args.force)
    if args.limit is not None:
        jobs = jobs[: args.limit]

    print(f"Planned: {len(jobs)} image(s). "
          f"quality={args.quality}  concurrency={args.concurrency}  "
          f"force={args.force}  dry_run={args.dry_run}")
    for j in jobs:
        base = f"  (edit from {j['base_path'].stem})" if j["base_path"] else ""
        print(f"  - {j['category']}/{j['stem']}.png  <= {j['raw_id']!r}{base}")

    if not jobs:
        print("Nothing to do.")
        return 0

    client = None if args.dry_run else OpenAI()

    results: list[tuple[str, str, Path, str]] = []

    def run_phase(phase: list[dict]) -> None:
        if not phase:
            return
        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futures = [
                pool.submit(
                    generate_one,
                    client,
                    category=j["category"],
                    raw_id=j["raw_id"],
                    stem=j["stem"],
                    prompt=j["prompt"],
                    quality=args.quality,
                    out_path=j["out_path"],
                    dry_run=args.dry_run,
                    base_path=j["base_path"],
                )
                for j in phase
            ]
            for fut in as_completed(futures):
                results.append(fut.result())

    # Base sprites first: palette-swap edits need the freshly generated reference.
    run_phase([j for j in jobs if j["base_path"] is None])
    run_phase([j for j in jobs if j["base_path"] is not None])

    ok = sum(1 for r in results if r[3] == "ok")
    fail = sum(1 for r in results if r[3] == "fail")
    dry = sum(1 for r in results if r[3] == "dry")
    print(f"\nDone. ok={ok}  fail={fail}  dry={dry}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
