# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [1.5.1] - 2026-12-19

### Changed

- **Simpler, explicit label colour rule.** If the user has not configured
  `label_color` anywhere (selection/atom, object or global), PDF labels now use
  plain black `(0, 0, 0)` regardless of the atom colour. If `label_color` is
  configured, that exact RGB colour is written unchanged; the viewport
  brightness lift/cap from 1.5.0 (which turned red into `(254, 19, 19)` and
  white into `(254, 254, 254)`) and the 1.5.0 warm-white default are removed.
- Editable label PDF text therefore uses exact palette values (red `#FF0000`,
  blue `#0000FF`, white `#FFFFFF`, custom colours rounded to 8-bit RGB), while
  untouched labels are `#000000`.
- Test suite updated to 270 tests; examples regenerated with exact label
  colours (`ubiquitin-editable-labels.pdf`: `Gly 10` `#FF0000`, `Asp 20`
  `#0000FF`).


## [1.5.0] - 2026-12-19

### Fixed

- **Label text colours now match the PyMOL window.** Previously editable PDF
  labels used the atom colour when `label_color` was unset, ignored
  object/global `label_color` values, and wrote raw palette colours instead of
  the colour PyMOL paints. Now:
  - the default label colour is PyMOL's warm white `(254, 250, 242)` rather
    than the atom colour;
  - object/global `label_color` values (white, yellow, red, custom colours,
    ...) are resolved through `cmd.get("label_color", object)`;
  - selection/custom colours are lifted/capped (`min(254, channel + 19)`) like
    PyMOL's viewport label shader, so red renders as `(254, 19, 19)`, blue as
    `(19, 19, 254)`, white as `(254, 254, 254)`, matching the window pixels
    within about one level.

### Changed

- **Simplified export dialog.** The Background field, the Editable text labels
  checkbox and the Match PyMOL viewport aspect ratio checkbox were removed
  from the Qt and Tk dialogs. The dialog now always uses the recommended
  defaults: background `auto` (follow PyMOL), labels as real editable PDF text,
  and height automatically matched to the current viewport aspect when width
  changes (Height can still be edited for a fixed frame). All options remain
  available in the `pdf` / `vector_pdf` commands.
- Test suite expanded to 271 tests (label colour resolution, viewport colour
  matching and PDF label colour integration).


## [1.4.0] - 2026-12-19

### Fixed

- **Colours no longer drift darker and smooth shading keeps its tonal layers.**
  VTracer collapses a smooth continuous gradient into a single average-colour
  path and rounds fill colours down by about one level (white became
  `#FEFEFE`). Tracing now first quantises the rendered PNG onto an unbiased
  RGB tonal grid (`quantize.py`, round-to-nearest, alpha untouched), then snaps
  VTracer's fills back onto that grid. Smooth gradients become real tonal bands
  (hundreds of layers instead of one), pure white stays `255`, and background /
  interior colours stay at their original brightness.
- **Export framing now matches the PyMOL window.** When `height` is omitted or
  `0`, it is derived from the current PyMOL viewport aspect ratio for the
  requested width (e.g. 2400×1350 for a 16:9 window, 2400×1800 for 4:3). The Qt
  and Tk dialogs start with that height and offer **Match PyMOL viewport aspect
  ratio** (checked by default) which updates height as width changes. The fixed
  4:3 frame is still available by giving an explicit height.

### Changed

- Viewport rendering (`ray=0`, matching the window's lighting, shadows and
  selection highlights) and editable text labels remain the defaults.
- Detail presets were retuned for colour fidelity: `compact` (8-level grid,
  speckle 4, layer difference 24), `balanced` (8-level grid, speckle 2, layer
  difference 16), `fine` (default, 4-level grid, speckle 1, layer difference
  8), `ultra` (2-level grid, speckle 0, layer difference 2).
- Test suite expanded to 267 tests (quantisation, exact colour stability,
  gradient layers, colour bias, auto viewport aspect, worker integration and
  the existing suites).


## [1.3.0] - 2026-12-19

### Added

- **Editable PDF text labels (default)**: visible PyMOL labels are removed from
  the raster pass and written as real PDF text objects using standard WinAnsi
  Helvetica fonts (regular/bold/italic/bold-italic mapped from `label_font_id`).
  Importing the PDF into Adobe Illustrator now yields whole editable text
  strings instead of traced outlines. Label text, colour, object-level size,
  2D `label_position` offsets and optional outline colour are read from PyMOL.
- New `editable_text=1|0` option for `pdf` / `vector_pdf`, plus an
  **Editable text labels** checkbox (checked by default) in both the Qt and Tk
  dialogs.
- Labels containing characters outside WinAnsi (for example Chinese or Greek)
  automatically fall back to traced vector outlines with a clear warning, so no
  text is lost. `editable_text=0` forces outline tracing for all labels.
- New labeled example `examples/output/ubiquitin-editable-labels.pdf` with
  editable `Gly 10` / `Asp 20` text objects.

### Changed

- All PyMOL exports (headless, GUI `ray=0` and `ray=1`) now render, trace and
  write in the isolated worker from a temporary `.pse` session, so no export
  path touches OpenGL readback or VTracer inside the interactive process.
- The PDF writer embeds Type1 font dictionaries only when text labels are
  present; PDFs without labels keep the exact previous structure.
- Test suite expanded to 227 tests (editable text, font/encoding handling,
  projection/offset matching PyMOL, fallback and worker rendering).


## [1.2.0] - 2026-12-18

### Fixed

- **Save crash / PyMOL exiting during export**: rendering, VTracer tracing and
  PDF writing now run in an isolated child process (`worker.py`). In the
  interactive GUI, viewport-mode exports (`ray=0`) additionally render from a
  temporary `.pse` session in that child process instead of calling OpenGL
  readback from the Qt dialog callback, which crashed some Windows graphics
  drivers. A native fault now produces a normal error dialog instead of closing
  PyMOL.
- Default save location changed from the working directory to
  `Desktop\pymol_vector.pdf` (honours Windows Desktop folder redirection).

### Changed

- Higher-fidelity tracing presets: new default `fine` uses
  `filter_speckle=1`, `layer_difference=6`, `path_precision=3`; `balanced`
  improved; new `ultra` preset (`filter_speckle=0`, `layer_difference=2`) for
  maximum fidelity.
- New `supersample` option (`1`, `2` or `3`, default `1`) to render/trace at
  N× resolution and scale the paths onto the same logical page size; exposed in
  the GUI as `Supersample` and in commands as `supersample=2`.
- `pdf`/GUI defaults now use the viewport renderer (`ray=0`, matching what is
  shown in the PyMOL window) and `detail=fine`; ray tracing remains available
  with `ray=1` / the checkbox.
- Test suite expanded to 185 tests (worker isolation, supersampling, Desktop
  default output, new presets).


## [1.1.0] - 2026-12-18

### Added

- **PNG-style `pdf` command**: `pdf figure.pdf` or
  `pdf figure.pdf, 2400, 1800, 300, 1` (positional order matches `png`:
  filename, width, height, dpi, ray). `vector_pdf` remains a compatible alias.
- **`File → Export Image As → PDF...`** entry in PyMOL's main menu bar (Qt and
  Tk) that opens the Vector PDF Exporter dialog; keeps the existing
  `Plugin → Vector PDF Exporter...` entry as an alternative.
- **Drop-in Windows package**: the release ZIP now bundles the VTracer 1.0.0
  Windows x86-64 runtime (`cp38-abi3`) under
  `pymol_vector_pdf/_vendor/vtracer/` together with its MIT license text.
  Extracting the ZIP into PyMOL's `Lib\site-packages\pmg_tk\startup\` folder is
  sufficient — no `pip install` or network access is required.
- `src/pymol_vector_pdf/menu.py` with idempotent menu-data injection, live
  `Pmw.MenuBar` and Qt `QMenu` handling.
- `tests/test_menu.py` (menu injection, Tk path, Qt path, real PyQt5 action),
  a bundled-VTracer test, and packaging checks for the vendored runtime.
- `[gui]` optional extra (`PyQt5>=5.15`); `scripts/setup_windows.ps1` now
  installs PyQt5 so a fresh Windows environment gets a working PyMOL GUI.
- `THIRD_PARTY_NOTICES.md` documenting the bundled VTracer license.

### Changed

- `scripts/build_plugin.py` and `scripts/install_plugin.py` now package/copy
  the complete plugin tree (including `_vendor/` and `menu.py`); the ZIP grows
  from ~18 KiB to ~0.9 MiB because it is self-contained.
- `tracer.py` prefers the bundled VTracer runtime on Windows and falls back to
  an installed `vtracer>=1.0.0` package on other platforms.
- README and CONTRIBUTING updated for the drop-in
  Windows workflow and version 1.1.0.


## [1.0.0] - 2026-12-18

### Added

- `vector_pdf` PyMOL command and `Vector PDF Exporter...` dialog (Qt or Tk).
- Single-page PDF 1.4 writer that emits only Bezier/path operators — no raster
  images, no XObjects, no embedded fonts.
- PyMOL viewport rendering in ray-traced (`ray=1`) or fast draw (`ray=0`) mode.
- Detail presets `compact`, `balanced`, and `fine` built on VTracer 1.0.
- Background modes: `auto`, `transparent`, named PyMOL colours, and `#RRGGBB`.
- Optional intermediates (`keep_work=1`): `<name>_pymol.png` and `<name>_traced.svg`.
- Standalone helper `vectorize_png_to_pdf()` for existing PNG renders.
- Repository tooling: `scripts/build_plugin.py`, `scripts/install_plugin.py`,
  `scripts/check_pdf.py`, `scripts/setup_windows.ps1`.
- Examples from RCSB PDB entries 1UBQ, 1CRN, and 4HHB, with exported PDFs.
- Test suite covering PDF generation, tracing, validation, a PyMOL headless
  integration run, and a Tk dialog smoke test.
- GitHub Actions CI (Windows + Linux) and tag-triggered release workflow.
