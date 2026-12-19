# PyMOL Vector PDF Exporter

![Version](https://img.shields.io/badge/version-1.5.1-blue.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![PyMOL 3.x](https://img.shields.io/badge/PyMOL-3.x-2f6f44.svg)](https://github.com/schrodinger/pymol-open-source)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab.svg)

A PyMOL plugin that exports the current molecular view as a **true vector PDF**: smooth Bezier paths for the structure, **real editable PDF text for labels**, and **zero embedded raster images**.

- **Editable text labels** (Helvetica, WinAnsi): every visible PyMOL label becomes one editable PDF text object, ready for Adobe Illustrator, Inkscape, Acrobat or Affinity Designer.
- **Faithful colours and tonal layers**: an unbiased tonal pre-pass plus colour snapping prevents VTracer from darkening colours or flattening smooth shading into a single average-colour patch.
- **WYSIWYG viewport rendering by default** (`ray=0`), matching the PyMOL window's lighting, shadows, selection highlights and colours.
- **Window-matched framing**: the export height automatically follows the current PyMOL viewport aspect ratio when no explicit height is given.
- **No crash on save**: all rendering, tracing and PDF writing happen in an isolated worker process using a temporary `.pse` session copy; the live scene is never modified.
- **Drop-in on Windows x64**: the release ZIP bundles the VTracer runtime. Extract it into PyMOL's startup folder and restart - no `pip install` is required.

![Hemoglobin tetramer and heme groups exported as a vector PDF](docs/assets/hemoglobin-heme.jpg)

## Table of contents

- [Requirements](#requirements)
- [Download and installation](#download-and-installation)
  - [Option A - Release ZIP, drop-in on Windows (recommended, no pip)](#option-a---release-zip-drop-in-on-windows-recommended-no-pip)
  - [Option B - PyMOL Plugin Manager](#option-b---pymol-plugin-manager)
  - [Option C - Windows one-shot setup from a source checkout](#option-c---windows-one-shot-setup-from-a-source-checkout)
  - [Option D - pip / source install (Windows, Linux, macOS)](#option-d---pip--source-install-windows-linux-macos)
  - [Verify the installation](#verify-the-installation)
  - [Upgrade and uninstall](#upgrade-and-uninstall)
- [Quick start](#quick-start)
  - [GUI](#gui)
  - [PyMOL command line](#pymol-command-line)
  - [Running from a terminal (headless PyMOL)](#running-from-a-terminal-headless-pymol)
  - [Python API](#python-api)
- [Parameters reference](#parameters-reference)
- [Editable labels: text, colours and fonts](#editable-labels-text-colours-and-fonts)
- [Colour fidelity, viewport rendering and framing](#colour-fidelity-viewport-rendering-and-framing)
- [Examples and gallery](#examples-and-gallery)
- [Troubleshooting / FAQ](#troubleshooting--faq)
- [Limitations and notes](#limitations-and-notes)
- [Verification and testing](#verification-and-testing)
- [Repository layout](#repository-layout)
- [Building release assets and uploading to GitHub](#building-release-assets-and-uploading-to-github)
- [Acknowledgements and licence](#acknowledgements-and-licence)

## Features

- **True vector PDF 1.4** - filled path operators (`m`, `l`, `c`, `h`, `f`/`f*`) for the structure, optionally real text objects (`BT ... ET`, `Tj`). No image XObjects exist in the writer; `/Subtype /Image` count is always 0.
- **Editable text labels, fixed on in the GUI** - visible `label` text is removed from the raster pass and written as real PDF text using standard Helvetica fonts (regular, bold, oblique, bold-oblique). Whole labels stay single text objects instead of being traced into separate outlines.
- **Explicit label colour rule** - if `label_color` was never set, PDF labels are plain black `#000000` regardless of atom colour; if `label_color` was set (selection/atom, object or global, including custom colours), that exact RGB value is used.
- **Viewport-matched rendering by default** - `pdf` and the GUI default to `ray=0` (PyMOL's live viewport renderer); `ray=1` switches to the ray tracer.
- **Colour-faithful tracing** - smooth gradients are pre-quantised into unbiased tonal bands before VTracer sees them, and traced fills are snapped back to the same grid. Pure white stays `255` (never `254`), interior colours are no longer systematically darker, and gradients keep dozens to thousands of layers instead of collapsing to one average colour.
- **Automatic aspect ratio** - when `height` is omitted or `0`, it is derived from `cmd.get_viewport()` for the requested width (16:9 window -> 2400x1350; 4:3 -> 2400x1800). In the GUI, Height updates automatically when Width changes.
- **Safe by design** - every export renders, traces and writes in an isolated `worker.py` child process from a temporary `.pse` session. Native OpenGL or VTracer faults cannot close PyMOL, and background/label settings of the live scene stay untouched.
- **Built-in presets** - `compact`, `balanced`, `fine` (default) and `ultra`, plus optional `supersample=2/3` for extra fine-line fidelity.
- **Three entry points** - `File -> Export Image As -> PDF...`, `Plugin -> Vector PDF Exporter...`, and the `pdf` command (`vector_pdf` remains a compatible alias).
- **Desktop output by default** - the save dialog starts at `Desktop\pymol_vector.pdf`.
- **No third-party PDF dependencies** - PDF writing, SVG path parsing, PNG tonal quantisation and validation use only the Python standard library. VTracer is used for tracing and is bundled in the Windows ZIP.

## Requirements

- **PyMOL 3.x**. Tested with `pymol-open-source 3.2.0a0.post5859`, Python 3.12 and PyQt5 5.15 on Windows 10 x64; Linux CI runs the suite under Xvfb. PyMOL 2.x is not tested.
- **Windows 10/11 x64** for the drop-in release ZIP (the bundled `vtracer.pyd` is a `cp38-abi3` build for 64-bit Python 3.8+). No `pip install` and no separate VTracer install are needed for this route.
- **Linux / macOS or pip/source installs**: Python 3.9+ and `vtracer>=1.0.0` (installed automatically as a package dependency). PyQt5 is optional for the default headless tests.
- **Optional dev tools for the tests and previews**: `pytest`, `pymupdf`, `pillow`, `build` (see `.[dev]` in `pyproject.toml`).

## Download and installation

Close PyMOL before installing or replacing plugin files, then start it again afterwards.

### Option A - Release ZIP, drop-in on Windows (recommended, no pip)

1. **Download the plugin ZIP**: [`release/pymol_vector_pdf-1.5.1.zip`](release/pymol_vector_pdf-1.5.1.zip) is included in this repository. After the repository is published, the same file is attached to the GitHub **Releases** page. The wheel and source distribution (`pymol_vector_pdf-1.5.1-py3-none-any.whl`, `pymol_vector_pdf-1.5.1.tar.gz`) and `SHA256SUMS.txt` are in the same `release/` folder.
2. **Find PyMOL's `pmg_tk\startup` folder**:

   | PyMOL installation | Typical startup folder |
   | --- | --- |
   | Official pip package / virtual environment | `<PyMOL env>\Lib\site-packages\pmg_tk\startup\` |
   | Conda environment | `<conda root>\envs\<PyMOL env>\Lib\site-packages\pmg_tk\startup\` |

   If you cannot find it, ask PyMOL's Python:

   ```powershell
   <PyMOL env>\python.exe -c "import pmg_tk.startup; print(pmg_tk.startup.__path__[0])"
   ```

3. **Extract the ZIP directly into that `startup` folder.** The archive already has the correct top-level package directory, so the result must look like:

   ```text
   ...\pmg_tk\startup\pymol_vector_pdf\__init__.py
   ...\pmg_tk\startup\pymol_vector_pdf\menu.py
   ...\pmg_tk\startup\pymol_vector_pdf\core.py
   ...\pmg_tk\startup\pymol_vector_pdf\gui.py
   ...\pmg_tk\startup\pymol_vector_pdf\labels.py
   ...\pmg_tk\startup\pymol_vector_pdf\worker.py
   ...\pmg_tk\startup\pymol_vector_pdf\_vendor\vtracer\vtracer.pyd
   ```

   Do **not** create an extra nested folder such as `...\startup\pymol_vector_pdf\pymol_vector_pdf\__init__.py`; if that happens, move the inner folder up one level.
4. Start PyMOL. The menu `File -> Export Image As -> PDF...` and the `pdf` command are available immediately.

No `pip install`, no network access and no separate `vtracer` installation are needed for this route. The bundled runtime is tried first; if it cannot be loaded (for example on Linux/macOS or after an unusual ABI problem), the plugin falls back to an installed `vtracer` package and reports an actionable error with the Python path to use if neither works.

### Option B - PyMOL Plugin Manager

1. In PyMOL choose `Plugin -> Plugin Manager -> Install New Plugin -> Install from local file`.
2. Select `pymol_vector_pdf-1.5.1.zip` and restart PyMOL.
3. Windows x64 needs no extra dependencies. On Linux/macOS install VTracer into PyMOL's Python environment first:

   ```bash
   <PyMOL env>/bin/python -m pip install "vtracer>=1.0.0"
   ```

### Option C - Windows one-shot setup from a source checkout

These scripts create a dedicated virtual environment, install PyMOL, PyQt5 and VTracer, install this package in editable mode, and copy the plugin into PyMOL's startup directory:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
scripts\start_pymol.bat
```

Add `-Dev` to also install the test/documentation dependencies:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1 -Dev
```

### Option D - pip / source install (Windows, Linux, macOS)

```powershell
# Windows (PowerShell), from the repository root
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[pymol,gui,dev]"
.venv\Scripts\python.exe scripts\install_plugin.py
.venv\Scripts\pymol.exe
```

```bash
# Linux / macOS
python -m venv .venv
.venv/bin/python -m pip install -e ".[pymol,dev]"
.venv/bin/python scripts/install_plugin.py
```

- `[pymol]` installs open-source PyMOL; `[gui]` adds PyQt5 for the Qt GUI on Windows; `[dev]` adds pytest, PyMuPDF, Pillow and build.
- For core PDF/tracing helpers only, `pip install -e .` is enough; VTracer is pulled in as a dependency.
- `scripts/install_plugin.py` copies the complete package (including `_vendor/vtracer`) into `pmg_tk\startup\pymol_vector_pdf\` for the active environment.

### Verify the installation

In a new PyMOL session, check that the menu `File -> Export Image As -> PDF...` exists. You can also inspect the loaded version in PyMOL's command line:

```text
python
import pmg_tk.startup.pymol_vector_pdf as p
print(p.__version__)
python end
```

Expected output: `1.5.1`. Then run a first export:

```text
pdf H:/tmp/test.pdf, background=white
```

The PyMOL log should print a summary such as `Vector PDF written: ...`, page size, vector path count, `embedded raster images: 0`, and the number of editable text labels.

### Upgrade and uninstall

- **Upgrade**: close PyMOL, replace the existing `pmg_tk\startup\pymol_vector_pdf` folder with the contents of the newer release ZIP (delete or move the old folder first), then restart PyMOL. With pip, run `pip install -U` on the newer wheel/sdist.
- **Uninstall**: remove the `pymol_vector_pdf` folder from PyMOL's `startup` directory (or use Plugin Manager), and for a pip install run `python -m pip uninstall pymol-vector-pdf`.

## Quick start

### GUI

1. Prepare the view in PyMOL (orientation, colours, representations, labels, optional selection). The default uses the viewport renderer (`ray=0`), matching the window's lighting, shadows and selection highlights.
2. Click `File -> Export Image As -> PDF...` (alternative entry: `Plugin -> Vector PDF Exporter...`; Tk menu path: `Plugin -> Vector PDF Exporter -> Export current view as Vector PDF...`).
3. The **Vector PDF Exporter** dialog opens with the save path, width, height, resolution, detail, supersample and page size. The recommended defaults are fixed inside the plugin and do not need controls:
   - **Background**: `auto` - follows the current PyMOL background and `opaque_background` setting.
   - **Editable text labels**: enabled - visible labels become real PDF text objects.
   - **Aspect ratio**: initial height follows the current PyMOL viewport aspect ratio; changing **Width** updates **Height** automatically. You can still edit Height manually for a fixed frame (for example a 4:3 journal figure).
4. Optional controls kept in the dialog:
   - **Detail**: `compact`, `balanced`, `fine` (default), `ultra`.
   - **Supersample**: `1x` (default), `2x`, `3x` - extra fine-line fidelity, slower and larger.
   - **Ray-trace before tracing**: optional `ray=1`; lighting, shadows and selection highlighting then differ from the window.
   - **Keep intermediate PNG and SVG next to the PDF**: useful for debugging (`<name>_pymol.png`, `<name>_traced.svg`).
5. Click **Export PDF**. The dialog waits while the isolated worker renders, traces and writes the PDF (normally several seconds to about half a minute depending on scene size, resolution and detail), then shows a summary: page size, vector paths, editable text labels, embedded raster images (always 0), PDF size and output path. If any label contains characters outside WinAnsi, the summary warns that labels were kept as vector outlines.

The default output path is `Desktop\pymol_vector.pdf` (the Windows Desktop folder, honouring folder redirection). The live PyMOL scene, background and label visibility are never modified by an export.

> Note: if you resize the PyMOL window while the dialog is open, close and reopen the dialog to pick up the new viewport aspect ratio.

### PyMOL command line

The primary command is `pdf`, styled after PyMOL's `png` command:

```text
pdf filename [, width [, height [, dpi [, ray]]]] [keyword=value ...]
```

`vector_pdf` is a compatible alias that keeps the older positional order; the keyword arguments are identical, and using keywords is recommended in scripts.

```text
# Simplest: viewport render, fine detail, editable labels, height from window aspect
pdf figure.pdf

# White background, explicit width, height auto-follows window aspect
pdf figure.pdf, width=2400, detail=fine, background=white

# Force a fixed 4:3 frame (2400 x 1800) at 300 DPI, viewport render
pdf figure.pdf, 2400, 1800, 300, 0, background=white

# Transparent background for overlays in Illustrator / PowerPoint
pdf figure.pdf, background=transparent

# Custom dark background, compact output
pdf figure.pdf, background=#101820, detail=compact

# Highest colour/tonal fidelity (largest file, slowest tracing)
pdf figure.pdf, detail=ultra, background=white

# Supersample thin sticks / lines at 2x resolution
pdf figure.pdf, detail=fine, supersample=2, background=white

# Optional ray tracing instead of viewport rendering
pdf figure.pdf, ray=1, detail=fine, background=white

# Force all labels to be traced as outlines (no editable text)
pdf figure.pdf, editable_text=0

# Keep intermediate PNG and traced SVG next to the PDF
pdf "C:/Users/me/fig.pdf", width=3000, dpi=300, keep_work=1

# Compatible alias
vector_pdf figure.pdf, background=white, detail=fine

# Batch export inside a .pml script
pdf H:/figures/figure1.pdf, width=2400, detail=ultra, background=white
pdf H:/figures/figure2.pdf, width=2400, detail=fine, background=transparent
```

- A missing `.pdf` extension is appended automatically; missing parent directories are created.
- Quote paths that contain spaces.
- In PyMOL 3.2, commands submitted through `cmd.do(...)` or a `.pml` file may run asynchronously. Calling `cmd.pdf(...)`, `cmd.vector_pdf(...)` or `export_vector_pdf(...)` from Python is synchronous.
- Commands in the GUI and headless sessions use the same pipeline; there are no separate code paths.

### Running from a terminal (headless PyMOL)

You can execute a `.pml` script without opening the PyMOL window:

```powershell
# Windows, project environment created by setup_windows.ps1
.venv\Scripts\pymol.exe -cq examples\example.pml

# Windows, any environment where the plugin ZIP was extracted to pmg_tk\startup
<PyMOL env>\Scripts\pymol.exe -cq my_export.pml
```

```bash
# Linux / macOS
pymol -cq my_export.pml
```

Example `.pml` script:

```text
load H:/structures/1UBQ.pdb, ubiquitin
hide everything
show cartoon, ubiquitin
spectrum count, rainbow, ubiquitin, byres=1
bg_color white
set opaque_background, on
orient ubiquitin
zoom ubiquitin, 2
pdf H:/figures/ubiquitin.pdf, width=2400, detail=fine, background=white, ray=0
```

If `pdf` is not yet registered in a headless session (for example when using a pip editable install rather than a startup copy), add:

```text
python
import pymol_vector_pdf  # registers pdf / vector_pdf
python end
```

A ready-to-run script is provided in [`examples/example.pml`](examples/example.pml). Headless sessions started with `-cq` may default to `opaque_background=off`; pass `background=white` explicitly if you want an opaque white page.

### Python API

```python
import pymol

pymol.finish_launching(["pymol", "-cq"])  # start PyMOL before using cmd
from pymol import cmd
from pymol_vector_pdf import export_vector_pdf

cmd.load("examples/data/1UBQ.pdb", "ubiquitin")
cmd.hide("everything")
cmd.show("cartoon", "ubiquitin")
cmd.spectrum("count", "rainbow", "ubiquitin", byres=1)
cmd.bg_color("white")
cmd.set("opaque_background", "on")
cmd.orient("ubiquitin")
cmd.zoom("ubiquitin", 2)

# Optional labels: unset label_color -> black in PDF; configured -> exact colour
cmd.label("resi 10 and name CA", '"Gly 10"')
cmd.set("label_color", "red", "resi 10 and name CA")

result = export_vector_pdf(
    "ubiquitin.pdf",
    width=2400,          # height omitted -> follows the current viewport aspect
    dpi=300,
    detail="fine",
    supersample=1,
    background="white",
    ray=False,
    editable_text=True,
)
print(result.path_count, result.text_count, result.page_width_pt, result.page_height_pt)
print(result.summary())
```

`export_vector_pdf(...)` returns an `ExportResult` with: `output`, `width`, `height`, `dpi`, `detail`, `background`, `ray`, `transparent`, `path_count`, `text_count`, `editable_text`, `pdf_bytes`, `png_bytes`, `elapsed_seconds`, `page_width_pt`, `page_height_pt`, `supersample`, `intermediate_png`, `intermediate_svg` and `warning`.

Converting an existing PNG render to a vector PDF needs neither PyMOL nor a session:

```python
from pymol_vector_pdf import vectorize_png_to_pdf

result = vectorize_png_to_pdf("render.png", "render.pdf", dpi=300, detail="fine")
print(result.path_count, result.text_count, result.pdf_bytes)
```

The standalone PNG route applies the same tonal quantisation/colour snapping and detail presets, but has no PyMOL labels (the PNG pixels are traced, including any labels already baked into it). See [`examples/export_demo.py`](examples/export_demo.py) for a complete headless command-line example.

## Parameters reference

### `pdf` / `vector_pdf` / `export_vector_pdf()`

| Parameter | Default | Values | Notes |
| --- | --- | --- | --- |
| `filename` | required | `.pdf` path | Relative paths use the current working directory; `.pdf` is appended when missing; parent directories are created. |
| `width` | `2400` | 64-12000 px | Logical output width. `width * supersample` must not exceed 12000. |
| `height` | `0` = auto | 64-12000 px, or `0`/omitted | Auto height = `round(width * viewport height / viewport width)`, clamped to 64-12000. A 4:3 viewport gives 1800 for width 2400; a 16:9 viewport gives 1350. In Python, `height=None` or omitted also means auto. Pass an explicit value to force a fixed frame. |
| `dpi` | `300` | 36-2400 | Resolution used for the physical page size: inches = logical pixels / DPI; points = pixels * 72 / DPI. |
| `detail` | `fine` | `compact`, `balanced`, `fine`, `ultra` | Colour and path fidelity preset, see the table below. |
| `supersample` | `1` | `1`, `2`, `3` | Render and trace at N x resolution, then scale paths onto the same logical page. Reduces aliasing on thin sticks/text edges; slower and larger. |
| `editable_text` | `1` | `0`, `1` | `1`: visible labels become real PDF text objects. Labels containing characters outside WinAnsi (Chinese, Greek, ...) trigger an outline fallback for all labels with a warning. `0`: trace all labels as outlines. |
| `background` | `auto` | `auto`, `transparent`, `white`, `black`, PyMOL colour name, `#RRGGBB`, `0xRRGGBB` | `auto` keeps the current `bg_rgb` and `opaque_background` setting (transparent when `opaque_background=off`). Explicit values are applied only inside the worker's session copy. |
| `ray` | `0` | `0`, `1` | `0`: PyMOL viewport renderer (matches the window). `1`: PyMOL ray tracer (lighting, shadows and selection highlighting differ from the window). |
| `keep_work` | `0` | `0`, `1` | `1` keeps `<name>_pymol.png` and `<name>_traced.svg` next to the output PDF. |
| `quiet` | `0` | `0`, `1` | Command only: `1` suppresses the summary printed to the PyMOL log. |

Boolean values accept `1/0`, `on/off`, `true/false`, `yes/no`. Colour names use PyMOL's palette (for example `white`, `black`, `gray70`, `salmon`, `tv_blue`); hex colours accept `#RRGGBB` or `0xRRGGBB`.

### Detail presets

All presets use `color_precision=8`, `clustering="color-cluster"`, `hierarchical="stacked"`, `mode="spline"`, `corner_threshold=60`, `length_threshold=4`, `splice_threshold=45` and `max_iterations=10`.

| Preset | RGB tonal grid step | Speckle filter | Layer difference | Path precision | Character |
| --- | ---: | ---: | ---: | ---: | --- |
| `compact` | 8 (max 4 levels/channel error) | 4 | 24 | 2 | Fewest paths, smallest files; still keeps discrete tonal bands. |
| `balanced` | 8 | 2 | 16 | 3 | Smaller files while keeping shading bands and readable details. |
| `fine` (default) | 4 (max 2 levels/channel error) | 1 | 8 | 3 | Colour-stable tracing with smooth shading bands and fine detail. |
| `ultra` | 2 (max 1 level/channel error) | 0 | 2 | 3 | Densest colour layers, closest to the raw render; largest files and slowest tracing. |

`detail=ultra` is the best choice when colour/tonal fidelity matters most; `balanced` or `compact` reduce file size for large/complex scenes. `supersample=2/3` is independent of the detail preset and multiplies render/trace pixels.

### Page size examples

| Pixels (width x height) | DPI | Page size (inches) | Page size (cm) | Typical use |
| --- | ---: | --- | --- | --- |
| 2400 x 1800 | 300 | 8 x 6 | 20.3 x 15.2 | 4:3 viewport with default width, single/double-column figure |
| 2400 x 1350 | 300 | 8 x 4.5 | 20.3 x 11.4 | 16:9 viewport with default width |
| 3600 x 2700 | 600 | 6 x 4.5 | 15.2 x 11.4 | Small high-resolution inset |
| 3600 x 2700 | 300 | 12 x 9 | 30.5 x 22.9 | Large main figure |
| 4800 x 3600 | 600 | 8 x 6 | 20.3 x 15.2 | High-resolution large figure (larger/slower) |

## Editable labels: text, colours and fonts

### How labels become PDF text

Visible labels selected by PyMOL's `rep labels` (`label` text) are read before rendering. The plugin records each label's text, effective colour, object-level `label_size`, `label_font_id`, `label_position` and `label_outline_color`, projects the anchor with PyMOL's camera matrix, hides the labels in the worker's session copy, and renders/traces the structure without them. The labels are then written as real PDF text objects (`BT /F1 ... Tf ... Tj ET`) at the projected positions.

- Each PyMOL label becomes **one** PDF text object (not one per glyph), centered on the atom anchor, using standard Helvetica fonts (`Helvetica`, `Helvetica-Bold`, `Helvetica-Oblique`, `Helvetica-BoldOblique`) mapped from `label_font_id` 5/6/7/8 (other IDs use regular). Fonts are referenced by name, not embedded; Illustrator/Acrobat use local Helvetica or a substitute.
- `label_size` and `label_font_id` are read from the object-state settings (matching PyMOL's renderer), not from per-selection values that PyMOL ignores.
- `label_position` 2D offsets are converted with PyMOL's measured screen-offset behaviour (47 px / 17 px per unit at label size 24 and 480 px height, with the outer saturation slope).
- `label_outline_color`, if set, is reproduced with PDF text rendering mode `2 Tr` (fill + stroke). The default is no outline.
- Hidden labels (`hide labels`) are not emitted. Labels that PyMOL depth-occludes behind geometry still appear as top-layer PDF text and can be deleted in Illustrator if unwanted.
- This guide only covers atom/object `label` text. Measurement numbers, distance dashes and other annotations drawn by PyMOL are part of the structure raster and remain vector outlines.

### Label colour rule (important)

| How `label_color` is configured | PDF label colour |
| --- | --- |
| **Not set anywhere** (default PyMOL state, regardless of atom colour) | **Black `#000000`** `(0, 0, 0)` |
| Selection / atom level: `set label_color, red, resi 10 and name CA` | Exact configured colour: `#FF0000` `(255, 0, 0)` |
| Object level: `set label_color, yellow, my_object` | Exact configured colour: `#FFFF00` `(255, 255, 0)` |
| Global: `set label_color, white` | Exact configured colour: `#FFFFFF` `(255, 255, 255)` |
| Custom colour: `set_color myteal, [0.1, 0.8, 0.7]` then `set label_color, myteal, selection` | Exact 8-bit RGB: `(26, 204, 178)` |

- **Colouring atoms alone does not set `label_color`**; untouched labels stay black in the PDF. To make a label match an atom colour, set `label_color` explicitly for that selection (or object/globally).
- No warm-white default and no brightness lift/cap are applied. PDF text colours are exactly the configured RGB values (custom floats rounded to 8-bit).
- Colour names are resolved through PyMOL's palette; custom `set_color` names are resolved too.

### Non-WinAnsi characters and fallback

PDF text uses standard Helvetica with `WinAnsiEncoding` (Western European characters: ASCII, accents, `Å`, `µ`, `±`, `°`, en/em dashes, etc.). If **any** visible label contains a character outside WinAnsi (for example Chinese, Japanese, Korean or Greek letters) or line breaks/tabs:

- `editable_text=1` automatically keeps **all** labels in the rendered image so they are traced as vector outlines; no text is lost.
- The export summary contains a warning naming the fallback.
- The resulting labels are still crisp vector shapes and correctly positioned, but cannot be edited as text in Illustrator.
- Use Latin/WinAnsi labels for editable text, or set `editable_text=0` to intentionally trace every label as outlines. (The GUI always keeps `editable_text=1`; this option is command-line/Python only.)

## Colour fidelity, viewport rendering and framing

### Viewport rendering (`ray=0`, default)

`pdf`, the GUI and `export_vector_pdf` default to `ray=0`: the same viewport renderer that draws the PyMOL window, including its lighting, shadows, transparency and selection highlights. Use `ray=1` only when you explicitly want PyMOL's ray tracer; ray tracing recalculates lighting/shadows and normally differs from the window (and can look darker or drop viewport-only selection overlays). The optional **Ray-trace before tracing** checkbox in the GUI defaults to off.

### Colour and tonal fidelity

VTracer has two behaviours that reduce colour fidelity: it collapses a smooth continuous gradient into a single average-colour path, and its fills tend to round colours down by about one level (pure white `255` becomes `254`). The plugin compensates before and after tracing:

1. **Unbiased tonal pre-quantisation** (`quantize.py`): the rendered PNG is decoded with a standard-library PNG reader and each RGB channel is rounded to the nearest preset grid step (never floored; alpha is untouched). Smooth shading becomes discrete tonal bands that VTracer can trace as separate layers. Pure white stays `255`, pure black stays `0`.
   - `compact` / `balanced`: step 8; `fine`: step 4; `ultra`: step 2.
2. **Colour snapping**: after tracing, every fill colour is snapped back onto the same grid, removing VTracer's downward drift and restoring exact grid colours. `trace_png_to_paths` is the only path used by the exporter.
3. **Unsupported PNG formats** (for example indexed PNGs passed to `vectorize_png_to_pdf`) fall back to tracing the original image unchanged; PyMOL's own renders are always 8-bit RGB/RGBA and use the quantised path.

Measured on the included examples and synthetic tests (PDF re-rasterised with PyMuPDF and compared pixel-by-pixel with the original render):

- 4HHB, 1200x900 white-background viewport render: the old `fine` pipeline turned white into `254` and made structure pixels about `2.64` luminance levels darker overall (`1.03` darker in the interior). The new `fine` pipeline keeps the background exactly `255` and reduces the differences to **-0.91** overall and **-0.03** in the interior, with a similar path count (6904 vs 7190).
- 600x400 smooth gradient: the old pipeline produced **1 average-colour path** (MAE 29.7); new `fine` produces **186 tonal bands** (MAE 1.71) and `ultra` **1767 bands** (MAE 0.65), with every channel mean within 1 level of the original after accounting for the grid step (compact/balanced step 8, fine step 4, ultra step 2).
- Flat grid-aligned colours survive tracing exactly after snapping (for example `(180, 120, 132)` stays `(180, 120, 132)` instead of drifting to `(179, 120, 131)`).

This remains vector tracing rather than pixel-exact reconstruction: edge anti-aliasing and very thin features may differ slightly from the raw render, especially at `supersample=1`. Use `detail=ultra` (and optionally `supersample=2`) for the closest match.

### Automatic viewport aspect ratio

PyMOL keeps the vertical field of view and changes the visible horizontal extent with the aspect ratio. Exporting at a fixed 4:3 size can therefore crop or shift a 16:9 window view. When `height` is omitted or `0`:

- `height = round(width * viewport_height / viewport_width)`, clamped to 64-12000, using `cmd.get_viewport()` at export time.
- Examples: 2400 width with a 4:3 viewport -> 1800 height; 2400 width with a 16:9 viewport -> 1350 height; 800 width with a 1280x720 viewport -> 450 height (192x108 pt at 300 DPI).
- In the GUI, the initial height and every Width change use this rule; editing Height manually lets you force a fixed frame until the next Width change.
- In commands/Python, pass an explicit `height` (for example `pdf fig.pdf, 2400, 1800, 300, 0`) when a journal or template requires a fixed frame.
- If the PyMOL window is resized while the GUI dialog is open, reopen the dialog to pick up the new viewport size.

### Transparent backgrounds

`background=transparent` (or `auto` when PyMOL's `opaque_background` is off) keeps background pixels fully transparent in the PDF; no background paths are generated. Transparent PDFs may look dark in dark-background viewers - composite them on white to judge the real appearance. Semi-transparent surfaces are most stable on an opaque background; on a transparent background their alpha is approximated by VTracer's binary alpha handling. Headless `-cq` sessions may default to `opaque_background=off`; use `background=white` for an opaque white page.

### Crash isolation and session safety

A native fault during viewport rendering (OpenGL readback from a Qt callback) or during VTracer tracing previously could terminate PyMOL (`VCRUNTIME140.dll` access violation). Now the parent process only saves a temporary `.pse` session; the worker child process loads it with headless PyMOL, applies background/label hiding to that copy, renders, traces and writes the PDF. Headless exports and `ray=1` exports use the same worker path, so there is one tested code path and a native fault becomes an error message instead of closing PyMOL. The live scene, background and label settings are never changed by an export.

## Examples and gallery

| Ubiquitin cartoon (white) | Hemoglobin + heme (white) | Crambin sticks (transparent) | Ubiquitin with editable labels (viewport) |
| :---: | :---: | :---: | :---: |
| ![Ubiquitin cartoon](docs/assets/ubiquitin-cartoon.jpg) | ![Hemoglobin with heme](docs/assets/hemoglobin-heme.jpg) | ![Crambin sticks on checkerboard](docs/assets/crambin-sticks-transparent.png) | ![Ubiquitin with editable labels](docs/assets/ubiquitin-editable-labels.jpg) |
| [ubiquitin-cartoon.pdf](examples/output/ubiquitin-cartoon.pdf) | [hemoglobin-heme.pdf](examples/output/hemoglobin-heme.pdf) | [crambin-sticks-transparent.pdf](examples/output/crambin-sticks-transparent.pdf) | [ubiquitin-editable-labels.pdf](examples/output/ubiquitin-editable-labels.pdf) |
| 8 x 6 in @ 300 DPI - 1789 paths - 426.6 KiB | 10 x 7.5 in @ 300 DPI - 15578 paths - 3553.6 KiB | 6 x 4.5 in @ 300 DPI - 3438 paths - 841.2 KiB | 8 x 6 in @ 300 DPI - 2890 paths + 2 editable text labels - 644.2 KiB |

The checkerboard behind the crambin example only visualises transparency in this README; the PDF contains no background. In the fourth example `Gly 10` is editable red text (`#FF0000`) and `Asp 20` is editable blue text (`#0000FF`); these are real PDF text objects (Helvetica), not outlines. Regenerate all four PDFs and previews with `examples/render_demos.py` (requires the `[dev]` extras for previews).

## Troubleshooting / FAQ

**The `File -> Export Image As -> PDF...` menu or the `pdf` command is missing.**
Make sure the complete `pymol_vector_pdf` folder (including `_vendor`) is under PyMOL's `pmg_tk\startup\`, with no extra nested folder, then fully quit and restart PyMOL. In a headless session you may need `import pymol_vector_pdf` after starting PyMOL.

**No usable VTracer backend was found.**
On Windows x64 the bundled runtime should load automatically. If it does not (or on Linux/macOS), install VTracer into the same Python environment as PyMOL:

```powershell
<python.exe shown in the error message> -m pip install "vtracer>=1.0.0"
```

**Labels are not editable text in Illustrator / Inkscape.**
Check that you are using version 1.5.1 and that `editable_text=0` was not passed on the command line (the GUI always keeps editable text on). Labels with characters outside WinAnsi (Chinese, Greek, ...) automatically fall back to outlines and the summary warns about it; use Latin labels for editable text.

**Label colour is unexpected.**
Colour is decided only by `label_color`: unset -> black `#000000` (even if atoms are coloured); set on a selection, object or globally -> that exact configured colour. Colouring atoms alone does not change PDF label colour. To make a label match an atom, run for example `set label_color, cyan, chain B and name CA`.

**The exported PDF looks darker than expected, or gradients look flat.**
Update to 1.5.1 and keep `ray=0` (do not enable Ray-trace). The tonal quantisation/snapping keeps pure white at 255 and preserves gradient layers; try `detail=ultra` for maximum fidelity. Also make sure the PDF viewer is compositing a transparent page on white rather than on black.

**The PDF composition is cropped or shifted compared with the PyMOL window.**
Leave `height` omitted/0 (the dialog does this automatically) so the page follows the current PyMOL viewport aspect ratio. If you resized the PyMOL window after opening the dialog, reopen the dialog. To force a template aspect ratio, type Height or pass an explicit `height`.

**Export takes a long time / the PDF is large.**
Tracing cost grows with pixels, detail and supersampling. Try lower width (for example 1800), `detail=balanced` or `compact`, `supersample=1`, simpler representations, or `set ray_shadows, 0`. `ultra`, `supersample=2/3` and complex scenes (such as 4HHB) are naturally slower and larger.

**The PDF is blank or transparent.**
At least one object must be visible and enabled with contrast against the background. `background=auto` follows PyMOL's `opaque_background`, which can be `off` in a fresh headless session - pass `background=white` explicitly. Check `keep_work=1` intermediates to inspect the rendered PNG.

**Why do labels appear that were not visible in the PyMOL window?**
PyMOL depth-tests labels against geometry; a label on the far side may be hidden in the viewport. The editable-label pass emits every `rep labels` label as top-layer text, so such labels can reappear. Delete them in Illustrator or hide them with `hide labels` before exporting.

**Why is the colour of a label different from the colour of the atom?**
Because label colour and atom colour are separate settings in PyMOL. The PDF intentionally follows `label_color` only; see the label colour table above.

**Does it work with non-ASCII paths or window titles?**
Yes. PNG rendering, VTracer, PDF writing and the worker were tested with Unicode paths and titles. Quote paths in commands when they contain spaces.

**How do I uninstall it?**
Remove `pymol_vector_pdf` from PyMOL's `pmg_tk\startup\` folder (or uninstall it via Plugin Manager); for a pip install also run `python -m pip uninstall pymol-vector-pdf`.

## Limitations and notes

- **Editable text covers PyMOL `label` text with WinAnsi characters only.** Standard Helvetica fonts are referenced, not embedded; Illustrator/Acrobat use local Helvetica or a substitute. Long strings may differ in width by a few percent from PyMOL's built-in font. Measurement numbers, distance dashes and other PyMOL annotations remain vector outlines.
- **Label colours follow `label_color` exactly** (unset = black, set = configured RGB). They are intentionally not matched to the PyMOL viewport's default warm white or its brightness lift, and not to atom colours.
- **Tracing is high-fidelity but not pixel-exact.** Tonal quantisation uses the preset grid (maximum half-step error per channel), removes systematic downward drift, and keeps gradients as many flat bands; edge anti-aliasing and sub-pixel details may still differ slightly, especially at `supersample=1`.
- **Label visibility quirks**: hidden labels (`hide labels`) are omitted; depth-occluded labels can reappear on top; any non-WinAnsi label causes the whole label set to fall back to outlines.
- **No atom-level semantics** in the structure: traced paths cannot be edited atom-by-atom in Illustrator; modify the PyMOL scene and re-export.
- **Transparent PDFs** may show dark halos in dark-theme viewers; composite on white. Semi-transparent surfaces are approximated on transparent backgrounds.
- **Single page** per export; compose multiple exports in your layout application for multi-panel figures.
- **Platform testing**: fully tested on Windows 10 x64 + Python 3.12 + PyMOL 3.2 + PyQt5 5.15 + VTracer 1.0.0. Linux CI runs the suite under Xvfb. The Tk fallback menu/dialog is smoke-tested; the primary tested GUI is PyQt5. PyMOL 2.x is untested.

## Verification and testing

### Included example PDFs

All four examples are checked with `scripts/check_pdf.py` (PyMuPDF based) and contain 0 embedded raster images:

| Example PDF | Pages | Page size | Vector paths | Raster images | Fonts (editable text) | Size |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| `examples/output/ubiquitin-cartoon.pdf` | 1 | 576 x 432 pt (8 x 6 in) | 1789 | **0** | 0 | 426.6 KiB |
| `examples/output/hemoglobin-heme.pdf` | 1 | 720 x 540 pt (10 x 7.5 in) | 15578 | **0** | 0 | 3553.6 KiB |
| `examples/output/crambin-sticks-transparent.pdf` | 1 | 432 x 324 pt (6 x 4.5 in) | 3438 | **0** | 0 | 841.2 KiB |
| `examples/output/ubiquitin-editable-labels.pdf` | 1 | 576 x 432 pt (8 x 6 in) | 2890 | **0** | 1 (Helvetica; `Gly 10` `#FF0000`, `Asp 20` `#0000FF`) | 644.2 KiB |

Check any PDF:

```powershell
python scripts/check_pdf.py examples\output\ubiquitin-editable-labels.pdf
# [VECTOR-ONLY] 1 page(s), 644.2 KiB, raster_images=0, vector_paths=2890
# page 1: 576.0 x 432.0 pt, images=0, paths=2890, fonts=1
```

### Test suite

The repository includes **270 tests** covering PDF generation, tracing presets, colour/tonal fidelity, editable label text and colour resolution, auto viewport aspect, worker isolation, menu injection (PyQt5 and `Pmw` paths), real headless PyMOL exports, Tk dialog export and packaging. The suite passes on Windows 10 + Python 3.12 + PyMOL 3.2 + PyQt5 5.15 + VTracer 1.0.0; Linux runs under Xvfb in CI.

```bash
python -m pytest -q                    # everything (270 tests)
python -m pytest -m "not integration"  # unit tests only, no PyMOL session needed
```

Real GUI checks performed for this release:

- PyQt5 PyMOL 3.2 dialog: simplified dialog shows only output/width/height/DPI/detail/supersample inputs and Ray-trace / Keep intermediate checkboxes; changing width 2400 -> 1200 updated height 1800 -> 900 (4:3 viewport); export produced 1163 paths + 2 editable labels, 0 images, about 2.0 s.
- Exported PDF span colours in that dialog test: red `GLY 10` = `#FF0000`; unset-colour `ASP 20` = `#000000`.
- Direct resolution checks: unset `label_color` -> `(0,0,0)` even when the atom is blue; global `white` -> `(255,255,255)`; global `red` -> `(255,0,0)`; object `yellow` -> `(255,255,0)`; selection `blue` on a red atom -> `(0,0,255)`; custom `(0.1,0.8,0.7)` -> `(26,204,178)`.
- Framing: exporting width 800 under `cmd.viewport(1280, 720)` with height omitted produced an 800x450 page (192x108 pt); explicit `height=600` produced 800x600. Resizing the real Qt window to 1500x850 reported viewport 1280x634 and the initial/auto height followed that ratio.
- Crash isolation: export paths that previously triggered a native `VCRUNTIME140.dll` access violation during GUI viewport export now finish in the worker without closing PyMOL.

## Repository layout

```text
.github/
  workflows/ci.yml            Windows + Linux tests, plugin ZIP build, example PDF checks
  workflows/release.yml       tag-triggered GitHub Release with ZIP, wheel, sdist, checksums
  ISSUE_TEMPLATE/             Bug report / feature request forms
  pull_request_template.md
src/pymol_vector_pdf/
  __init__.py                 Plugin metadata, pdf / vector_pdf commands, menu registration
  core.py                     Export pipeline, validation, background handling, auto viewport height
  labels.py                   Visible-label extraction, projection, label colours, WinAnsi checks
  quantize.py                 Standard-library PNG tonal quantisation (unbiased grid, alpha kept)
  tracer.py                   VTracer config, bundled runtime loading, quantised tracing, SVG parsing
  pdf.py                      SVG paths -> PDF operators, editable text and font dictionaries
  gui.py                      Qt / Tk dialogs, shared form validation, Desktop default path
  worker.py                   Isolated child process: session render, labels, tracing, PDF writing
  _version.py                 Version (1.5.1)
  _vendor/vtracer/            Bundled Windows x86-64 VTracer runtime and licence
tests/                        270 unit, integration, GUI and packaging tests
examples/
  data/                       RCSB PDB inputs (1CRN, 1UBQ, 4HHB; CC0)
  output/                     Four example vector PDFs
  render_demos.py             Rebuild example PDFs and docs/assets previews
  export_demo.py              Headless Python export example
  example.pml                 PyMOL .pml script example
scripts/
  build_plugin.py             Build plugin ZIP / wheel / sdist / SHA256SUMS
  install_plugin.py           Copy the plugin into PyMOL's startup directory
  check_pdf.py                Verify page size, vector paths, images and fonts
  setup_windows.ps1           One-shot Windows environment setup
  start_pymol.bat             Start PyMOL from the project environment
docs/assets/                  README preview images rendered from the example PDFs
release/                      Self-contained plugin ZIP, wheel, sdist and SHA256SUMS.txt
pyproject.toml, MANIFEST.in, LICENSE, README.md, CHANGELOG.md, CONTRIBUTING.md, THIRD_PARTY_NOTICES.md
```

## Building release assets and uploading to GitHub

### Rebuild release assets (maintainers)

```bash
python -m pip install build
python scripts/build_plugin.py --dist --out release
```

This writes `release/pymol_vector_pdf-1.5.1.zip` (drop-in/Plugin Manager ZIP), `pymol_vector_pdf-1.5.1-py3-none-any.whl`, `pymol_vector_pdf-1.5.1.tar.gz` and `release/SHA256SUMS.txt`. When bumping the version, update `pyproject.toml`, `src/pymol_vector_pdf/_version.py` and the `# Version:` header in `src/pymol_vector_pdf/__init__.py` together (a packaging test checks consistency). The prebuilt `release/` files in this folder are already the 1.5.1 assets; verify them with:

```powershell
# PowerShell
Get-FileHash release\pymol_vector_pdf-1.5.1.zip -Algorithm SHA256
Get-Content release\SHA256SUMS.txt
```

### Upload this folder to your GitHub repository

This folder is self-contained and contains no machine-specific files, virtual environments, downloaded PyMOL wheels or caches. To publish it:

1. Create a new empty repository on GitHub (for example `pymol-vector-pdf`, public, without an initial README/license).
2. From this `github` folder (which contains this README and the `.github` directory), either upload the files through **Add file -> Upload files** in the GitHub web UI, or use git:

   ```powershell
   git init
   git add .
   git commit -m "PyMOL Vector PDF Exporter 1.5.1"
   git branch -M main
   git remote add origin https://github.com/<your-github-username>/pymol-vector-pdf.git
   git push -u origin main
   ```

3. Optional: push a version tag to let the included **Release** workflow build and attach the ZIP/wheel/sdist/checksums automatically:

   ```powershell
   git tag -a v1.5.1 -m "PyMOL Vector PDF Exporter 1.5.1"
   git push origin v1.5.1
   ```

   Alternatively, create a GitHub Release manually and attach the four files from `release/`. The **CI** workflow runs the test suite on Windows and Linux for pushes and pull requests.

4. After publishing, open the repository README and check that the gallery images, example PDF links and `release/` links resolve; download the release ZIP from the Releases page and follow [Option A](#option-a---release-zip-drop-in-on-windows-recommended-no-pip) once on a clean PyMOL installation to verify the end-to-end experience.

## Acknowledgements and licence

- **Plugin code**: MIT License, see [`LICENSE`](LICENSE).
- [PyMOL Open-Source](https://github.com/schrodinger/pymol-open-source) - molecular graphics system maintained by Schrodinger; this plugin neither modifies nor redistributes PyMOL binaries. PyMOL is a trademark of its respective owner.
- [VTracer](https://github.com/visioncortex/vtracer) (MIT, Copyright (c) 2024 TSANG, Hao Fung) - raster-to-vector tracing engine. Its Windows x86-64 runtime is bundled under `src/pymol_vector_pdf/_vendor/vtracer/` with its licence text; see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
- Example coordinate files are from [RCSB PDB](https://www.rcsb.org/) (CC0 public domain): 1CRN, 1UBQ, 4HHB.
- Preview images in `docs/assets/` are rendered from the plugin's own example PDFs.
