# Visual style guides

These are ready-to-use textual style descriptions for Comic Factory's
**Visual styles** checklist (UI) or its repeated `--style-file` option (CLI).

| File | Look |
| --- | --- |
| `classic-fantasy-dnd.md` | Classic heroic high fantasy in the spirit of 1980s Dungeons & Dragons adventure illustration: painterly, warm, heroic, richly detailed. |
| `blade-runner.md` | Rain-soaked neo-noir cyberpunk in the spirit of the Blade Runner universe: dark, cinematic, neon-reflected, industrial, melancholic. |

Every file in this folder is listed in the form. The story, storyboard, script
and layout are shared; each **selected** style produces its own characters,
backgrounds, panels, pages and PDF.

## Use in the app

Open **+ New project** and either:

- tick the guides in the **Visual styles (one comic per selected style)**
  checklist — all bundled guides are selected by default — or
- upload an extra file with **…or upload an extra style guide**.
- Deselect a style to leave it out of this project.

## Use from the CLI

Repeat `--style-file` to produce one comic per style:

```powershell
.\.venv\Scripts\python.exe cli.py new --file data\demo\little-red-riding-hood.txt --style-file data\styles\classic-fantasy-dnd.md --style-file data\styles\blade-runner.md --pages 2
```

A single `--style-file` still produces one comic:

```powershell
.\.venv\Scripts\python.exe cli.py new --file data\demo\little-red-riding-hood.txt --style-file data\styles\blade-runner.md --pages 2
```

Every file is a complete art-direction brief. The Reference Analyst turns each
one into structured style fields; the Style Director and Visual Director then
carry those rules into that style's character portraits, background plates and
panel prompts.
