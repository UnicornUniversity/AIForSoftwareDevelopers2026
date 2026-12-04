# art-generator

Batch art generator for the Black Tower game. Reads the asset lists in
`../art/*.md`, builds a short style-locked prompt, and generates PNGs via the
OpenAI Image Generation API (`gpt-image-1`).

`../art/GAME_ART_STYLE.md` is the human-facing art direction document. It is
deliberately **not** sent to the model: `gpt-image-1` handles a compact brief
far better, and the full 2,400-token guide pushed outputs toward carved wooden
figurines. The brief lives in `STYLE_BRIEF` in `generate.py`; keep the two in
sync when the direction changes.

## Getting an OpenAI API key

`gpt-image-1` is billed through the standard OpenAI API. You need an account
with a paid balance and a key that has image-generation access.

1. **Create / sign in** at <https://platform.openai.com/>.
2. **Add billing.** Go to **Settings → Billing** and add a payment method, then
   top up credit (image generation is usage-metered; a few dollars is enough
   for a full Black Tower draft at `low` quality).
3. **Verify your organization for `gpt-image-1`.** Open **Settings → Organization → General**
   and complete the ID verification step. Without this, `gpt-image-1` calls
   fail with a 403 even if your key is valid. (DALL·E models do not require it,
   but this project uses `gpt-image-1`.)
4. **Create an API key.** Go to **API keys** (<https://platform.openai.com/api-keys>),
   click **Create new secret key**, give it a name like `black-tower-art`, and
   copy the `sk-...` value — it is shown only once.
5. **Store it locally.** In this folder, copy `.env.example` to `.env` and
   paste the key:

   ```
   OPENAI_API_KEY=sk-...
   ```

   The `.env` file is gitignored — never commit it, never paste the key into
   source files or Markdown.
6. **Sanity check** with a dry run (no API call) and then a tiny real run:

   ```bash
   python generate.py --dry-run --limit 1
   python generate.py --quality low --limit 1
   ```

   If the real call returns `401` the key is wrong; `403` typically means the
   organization is not yet verified for `gpt-image-1`.

### Cost control

- Start every new asset family with `--quality low` and `--limit 3` to
  calibrate. Only promote to `--quality medium` once the drafts look right.
- Set a **monthly usage limit** at **Settings → Billing → Limits** so a loose
  script cannot overspend.
- Keep an eye on **Usage** (<https://platform.openai.com/usage>) during big runs.

## Setup (on the generation machine)

```bash
cd art-generator
python -m venv .venv
.venv/Scripts/activate            # Windows
# source .venv/bin/activate       # macOS/Linux
pip install -r requirements.txt

cp .env.example .env
# edit .env and set OPENAI_API_KEY
```

Optionally copy `overrides.yaml.example` to `overrides.yaml` to override or
extend prompts for specific assets.

## Resolutions

`gpt-image-1` natively supports three sizes: `1024x1024`, `1024x1536` (portrait),
`1536x1024` (landscape). Each category uses the closest native size — downscaling
in CSS is cheap, upscaling at inference is lossy.

| Category | API size | Background | Game display |
|---|---|---|---|
| backdrops  | 1536x1024 | opaque      | full-bleed `.scene-art` (16:10) |
| enemies    | 1024x1536 | opaque, keyed to transparency | 1024×1024 transparent sprite |
| items      | 1024x1024 | opaque, keyed to transparency | 48×48 inventory icon |
| spells     | 1024x1024 | opaque, keyed to transparency | 48×48 spell icon |
| characters | 1024x1536 | opaque, keyed to transparency (border-connected mode) | 256×256 portrait |
| ui         | 1024x1024 | opaque, keyed to transparency | varies |

### Why sprites are keyed instead of using transparent mode

`gpt-image-1`'s native `background="transparent"` mode renders noticeably
coarser, figurine-like art: heavy uniform surface texture, malformed faces and
weapons, and inconsistent style. Generating on an opaque flat backdrop and
removing it locally (`key_out_backdrop` in `generate.py`) keeps the painted
illustration style. The backdrop colour is estimated from the most common
colour along the image border, so neutral white, warm cream and saturated gold
all key correctly; the key then removes pixels within a colour distance of it.
Characters use the border-connected mode, which only removes backdrop that
touches the edge of the frame, so pale skin, hair and clothing are preserved.
`normalize_sprite` (enemies, items, spells, UI) crops to the figure and centres
it on a 1024×1024 canvas so every asset shares the same scale and margin.


## Usage

```bash
# 3-image draft to review quality
python generate.py --quality low --limit 3

# Full draft of one category
python generate.py --category enemies --quality low

# One specific asset (raw ID or filename stem)
python generate.py --id ORC --quality low
python generate.py --id FIRST_BAT --quality medium

# Full-scope final run (omit --limit)
python generate.py --quality medium

# Replan without calling the API
python generate.py --dry-run --limit 5
```

Files land in `./output/<category>/<id>.png`. Reruns skip existing files;
add `--force` to regenerate.

### Publish to the game

```bash
python copy_to_game.py                   # copy everything
python copy_to_game.py --category items  # one category
python copy_to_game.py --dry-run         # preview
```

The game picks assets up at the next page load — no code change needed.
When the `ui` category is published, the script also writes
`game/public/assets/ui/_derived/`: the frame, panel, button and scroll images
cropped to their opaque bounding boxes (so CSS `border-image` 9-slice values
line up) plus a 32×32 sword cursor (browsers ignore larger cursor images).

## Prompt overrides

`overrides.yaml` (optional) can replace or augment the auto-prompt. Keys are
the raw IDs from `art/*.md` verbatim — for enemies that means spaces, e.g.
`"FIRST BANDIT"`, not `FIRST_BANDIT`.

```yaml
enemies:
  "FIRST BANDIT":
    extra: "A human bandit: hooded leather armour, sword, scarred face."

  "SECOND BANDIT":
    base: "FIRST BANDIT"
    extra: "Palette swap: charcoal-black hood, dark green tunic."

backdrops:
  forest-path-day:
    prompt: |
      Full custom prompt that replaces the auto-generated one entirely.
```

Keys per asset:

- `prompt` — full replacement prompt.
- `extra` — appended to the auto prompt.
- `edit_extra` — appended to a palette-swap edit prompt (falls back to `extra`).
- `base` — raw ID or filename stem of another sprite in the same category.
  The asset is produced with `images.edit` against that reference, which keeps
  base families (bandits, knights, orcs, …) visually consistent. Base sprites
  are generated first in each run.

See `overrides.yaml` and `overrides.yaml.example`.

UI IDs such as `frame-main` and `textbox-scroll` are not self-describing: the
generic prompt makes `gpt-image-1` draw character illustrations instead of UI
chrome. Give each UI asset a `prompt` override that names the element and its
shape (ornamental 9-slice border, parchment panel, HUD icon, dice face, …).

## Flags

- `--category <name>` — restrict to one or more categories (repeatable).
- `--id <raw-id-or-stem>` — single asset.
- `--quality low|medium|high` — gpt-image-1 quality tier.
- `--limit N` — stop after N images (handy for drafts).
- `--concurrency N` — parallel API calls (default 3).
- `--force` — regenerate even if the output file exists.
- `--dry-run` — print the plan and skip the API.
