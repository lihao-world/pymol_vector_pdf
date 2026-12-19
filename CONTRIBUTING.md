# Contributing

Thanks for considering a contribution! Bug reports, reproducible examples, and
focused pull requests are welcome.

## Development setup

```powershell
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[pymol,gui,dev]"
.venv\Scripts\python scripts\install_plugin.py
```

```bash
# Linux / macOS
python -m venv .venv
.venv/bin/python -m pip install -e ".[pymol,dev]"
.venv/bin/python scripts/install_plugin.py
```

`[gui]` installs PyQt5 so PyMOL opens its Qt GUI on Windows; on Linux/macOS
PyQt5 is optional for the default test suite.

On headless Linux run GUI/PyMOL tests under a virtual display:

```bash
xvfb-run -a python -m pytest -q
```

## Running tests

```bash
python -m pytest -q                    # everything (270 tests)
python -m pytest -m "not integration"  # unit tests only, no PyMOL needed
python scripts/check_pdf.py examples/output/hemoglobin-heme.pdf
```

The test suite uses real PyMOL headlessly, PyMuPDF for PDF inspection, a Tk
dialog smoke test (skipped when no display or Tk is available), and a real
PyQt5 menu-action test (skipped when PyQt5 is not installed).

## Project layout

| Path | Purpose |
| --- | --- |
| `src/pymol_vector_pdf/__init__.py` | PyMOL plugin metadata, `pdf` / `vector_pdf` commands, menu registration |
| `src/pymol_vector_pdf/menu.py` | `File → Export Image As → PDF...` injection for Qt and Tk menus |
| `src/pymol_vector_pdf/core.py` | Export pipeline, validation, background handling, viewport-aspect auto height |
| `src/pymol_vector_pdf/quantize.py` | Stdlib PNG reader + unbiased RGB tonal quantisation (keeps gradients as bands, white stays 255) |
| `src/pymol_vector_pdf/tracer.py` | VTracer configuration, bundled-runtime loading, quantised tracing, colour snapping and SVG path parsing |
| `src/pymol_vector_pdf/pdf.py` | SVG path → PDF operators and PDF 1.4 writer |
| `src/pymol_vector_pdf/gui.py` | Qt and Tk dialogs, shared form validation, Desktop default path |
| `src/pymol_vector_pdf/labels.py` | Visible-label extraction, camera projection, `label_position` offsets, label colour resolution (unset = black, configured object/global/selection `label_color` used exactly) and WinAnsi checks |
| `src/pymol_vector_pdf/worker.py` | Isolated child process: session render, editable-label extraction/hiding, tracing and PDF writing |
| `src/pymol_vector_pdf/_vendor/vtracer/` | Bundled VTracer 1.0.0 Windows x86-64 runtime and license |
| `scripts/` | Build, local install, PDF checker, Windows setup |
| `examples/` | Reproducible demo scripts, PDB inputs, exported PDFs |
| `tests/` | Unit, integration, and GUI tests |

## Design rules

- The PDF writer must never emit raster images or XObjects. Any new drawing
  primitive must be expressible as a PDF path/shading operator.
- Keep PyMOL's user settings untouched: export happens in a worker process
  using a temporary `.pse` session copy, so background, labels and viewport of
  the live scene are never modified.
- Preserve colour fidelity: traced fills must use the quantised palette/snapping
  path (`trace_png_to_paths`), never raw VTracer fills, and auto height must use
  the current PyMOL viewport aspect unless an explicit height is given.
- `pdf` is the primary PNG-style command (`filename, width, height, dpi, ray`); keep `vector_pdf` working as a compatible alias.
- GUI actions must call the same `export_vector_pdf()` pipeline as the command.
- `File → Export Image As → PDF...` must stay idempotent across Qt, Tk, and
  `get_menudata` rebuilds; never remove or rename PyMOL's built-in export items.
- Do not add a hard dependency on PyMOL for pure PDF/tracing helpers so they
  can be tested without launching PyMOL.
- The release ZIP must remain self-contained on Windows x64 (`_vendor/vtracer`
  included, license text included). Do not add other large binaries.

## Building release artifacts

```bash
python scripts/build_plugin.py --dist --out release
```

This generates `release/pymol_vector_pdf-<version>.zip` (for PyMOL's Plugin
Manager), wheel/sdist, and `release/SHA256SUMS.txt`. Update `CHANGELOG.md`,
`src/pymol_vector_pdf/_version.py`, and `pyproject.toml` together when bumping
the version (a packaging test checks that they match).

## Pull request checklist

- [ ] `python -m pytest -q` passes locally.
- [ ] New behaviour has tests and, when user-visible, README documentation.
- [ ] No binary build artifacts outside `release/`.
- [ ] No edits to third-party PDB coordinate files.
