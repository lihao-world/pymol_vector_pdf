# PyMOL Vector PDF Exporter

A PyMOL plugin that exports the current molecular view as a **true vector PDF** with **editable text labels** - ready for Adobe Illustrator. PDFs contain vector paths and real text, and **zero raster images**.

## Highlights

- **Editable labels for Adobe Illustrator** - every visible PyMOL `label` is written as a real PDF text object (standard Helvetica), not as traced outlines. Click it with Illustrator's Type tool to edit, retype, search or restyle the whole label.
- **True vector PDF** - filled Bezier paths for structures and real text for labels; no embedded raster images or image XObjects.
- **WYSIWYG viewport rendering by default** - `ray=0` matches the PyMOL window's lighting, shadows, selection highlights and colours. Optional `ray=1` uses the ray tracer.
- **Faithful colours and shading** - an unbiased tonal pre-pass plus colour snapping prevents VTracer from darkening colours or flattening gradients, and keeps pure white at 255.
- **True semi-transparent vector paths** - when PyMOL transparency is enabled (cartoon, sticks, spheres, surface, ribbon, nonbonded), the PDF keeps real `/ExtGState` alpha opacity over a transparent page or an opaque background rectangle.
- **Correct framing** - height follows the current PyMOL viewport aspect ratio automatically when no explicit height is given.
- **Safe exports** - rendering, tracing and PDF writing run in an isolated worker process using a temporary `.pse` copy; the live PyMOL scene is not modified and native faults do not close PyMOL.

## How it works

```text
PyMOL scene -> save temporary .pse session -> worker.py (headless PyMOL)
  1. Read visible labels (text, colour, size, style, offset) and project their
     anchors with PyMOL's camera matrix -> real PDF text objects (Helvetica).
  2. Render the view as RGBA at width x height (viewport renderer by default).
  3. Quantise colour channels to an unbiased tonal grid; if transparency
     settings are active, split alpha into bands and trace each band separately
     with VTracer (cutout mode, so opacity layers do not overlap and compound).
  4. Write a single-page PDF 1.4: vector paths + optional `/ca` opacity +
     optional background rectangle + editable text. No images or XObjects.
```

**Label colour rule:** if `label_color` has never been set, PDF labels are black `#000000` (they do not follow atom colours). If `label_color` is set on a selection/atom, object or globally, that exact RGB colour is used (for example `red` -> `#FF0000`; white `#FFFFFF`). Labels containing characters outside WinAnsi (such as Chinese or Greek) automatically fall back to traced vector outlines so no text is lost.

## Installation (PyMOL Plugin Manager)

1. On the GitHub repository page click **Code -> Download ZIP** and keep the downloaded ZIP as-is (for example `PyMOL-Vector-PDF-main.zip`); do not extract or rename it.
2. In PyMOL open **Plugin -> Plugin Manager -> Install New Plugin -> Install from local file** and select that downloaded ZIP.
3. Restart PyMOL. The menu **File -> Export Image As -> PDF...** and the `pdf` command are now available (alternative menu entry: **Plugin -> Vector PDF Exporter...**).

The downloaded repository ZIP is itself a valid PyMOL plugin package: its top-level folder (`<repository>-main`) contains `__init__.py`, which is exactly what Plugin Manager installs. The Windows x64 archive bundles the VTracer runtime and needs no extra packages. On Linux/macOS install VTracer into PyMOL's Python environment (`pip install "vtracer>=1.0.0"`). To upgrade, download the newer repository ZIP the same way and install it again, then restart PyMOL.

## Command line

The primary command is `pdf`, with the same argument style as PyMOL's `png`:

```text
pdf filename [, width [, height [, dpi [, ray]]]] [keyword=value ...]
```

- `filename` is required; `.pdf` is appended when omitted and parent folders are created automatically. Quote paths containing spaces.
- Defaults: `width=2400`, `height=0` (auto from the current viewport aspect ratio), `dpi=300`, `ray=0` (viewport), `detail=fine`, `supersample=1`, `background=auto`, `editable_text=1`.
- `vector_pdf` is a compatible alias with the same keyword arguments.

Detailed examples:

```text
# 1. Simplest export: viewport render, fine detail, editable labels, height
#    follows the PyMOL viewport aspect, background follows PyMOL's setting
pdf figure.pdf

# 2. Explicit width with white background; height still follows viewport aspect
pdf figure.pdf, width=2400, background=white

# 3. Fixed 4:3 frame: 2400 x 1800 px at 300 DPI (8 x 6 in), viewport render
pdf figure.pdf, 2400, 1800, 300, 0, background=white

# 4. Transparent background, for overlaying in Illustrator or PowerPoint
pdf figure.pdf, background=transparent

# 5. Custom dark background and a smaller, faster file
pdf figure.pdf, background=#101820, detail=compact

# 6. Maximum colour/tonal fidelity (largest file, slowest tracing)
pdf figure.pdf, detail=ultra, background=white

# 7. Supersample thin sticks/lines at 2x resolution
pdf figure.pdf, detail=fine, supersample=2, background=white

# 8. Optional ray tracing instead of viewport rendering
pdf figure.pdf, ray=1, detail=fine, background=white

# 9. Trace labels as outlines instead of editable PDF text
pdf figure.pdf, editable_text=0

# 10. Keep intermediate PNG and SVG files next to the PDF
pdf "C:/Users/me/fig.pdf", width=3000, dpi=300, keep_work=1

# 11. Compatible alias with keywords
vector_pdf figure.pdf, background=white, detail=fine
```

To control label colours, use PyMOL's `label_color` before exporting:

```text
label resi 10 and name CA, "Gly 10"
set label_color, red, resi 10 and name CA     # PDF label becomes #FF0000
label resi 20 and name CA, "Asp 20"            # no label_color -> black #000000
pdf figure.pdf, background=white
```

You can also put commands in a `.pml` script and run it headlessly, for example `pymol -cq script.pml`.

### Command options

| Option | Default | Purpose |
| --- | --- | --- |
| `width`, `height` | `2400`, `0` (auto) | Logical pixel size. Auto height = `round(width x viewport_height / viewport_width)` (4:3 gives 1800 for width 2400; 16:9 gives 1350). Pass an explicit `height` to force a frame. |
| `dpi` | `300` | Physical page size in inches = pixels / DPI. |
| `detail` | `fine` | `compact`, `balanced`, `fine` or `ultra`: more detail means more colour layers, larger files and slower tracing. |
| `supersample` | `1` | `1`, `2` or `3`: render/trace at higher resolution, then scale back to the same page size. |
| `ray` | `0` | `0` = viewport renderer (matches the window). `1` = ray tracer (shadows/lighting differ from the window). |
| `background` | `auto` | `auto`, `transparent`, `white`, `black`, a PyMOL colour name, `#RRGGBB` or `0xRRGGBB`. `auto` follows PyMOL's current background and `opaque_background` setting. |
| `editable_text` | `1` | `1` = labels become real editable PDF text. `0` = trace labels as vector outlines. |
| `keep_work` | `0` | `1` keeps `<name>_pymol.png` and `<name>_traced.svg` next to the PDF. |
| `quiet` | `0` | `1` suppresses the summary in the PyMOL log. |

## Export window and options

Open the window with **File -> Export Image As -> PDF...** (or **Plugin -> Vector PDF Exporter...**).

| Control | What it does |
| --- | --- |
| **Output PDF** + **Browse...** | Destination path. Defaults to `Desktop\pymol_vector.pdf`. |
| **Width (px)** | Output width in pixels (64-12000). Changing it recalculates Height from the current PyMOL viewport aspect ratio. |
| **Height (px)** | Output height in pixels. Starts at the viewport-matched value; edit it if you need a fixed frame (it is recalculated when Width changes). |
| **Resolution (DPI)** | Print resolution used for the PDF page size (36-2400). Page size in inches = pixels / DPI; centimetres are shown next to it. |
| **Page size** | Read-only live preview of the physical page size in inches and centimetres. |
| **Detail** | Fidelity preset. `compact`: fewest paths, smallest files. `balanced`: medium. `fine` (default): good shading layers and detail. `ultra`: densest colour layers, closest to the raw render, largest and slowest. |
| **Supersample** | `1x` (default, fast), `2x` or `3x`: renders at higher resolution before tracing, improving thin lines/sticks at the cost of time and file size. |
| **Ray-trace before tracing** | Unchecked by default (viewport renderer, same as the window). Check it to use PyMOL's ray tracer; lighting, shadows and selection highlights may then differ from the window. |
| **Keep intermediate PNG and SVG next to the PDF** | Keeps `<name>_pymol.png` (the render passed to tracing) and `<name>_traced.svg` beside the output for checking or debugging. |
| **Export PDF** | Runs the export in a worker process, then shows a summary: page size, number of vector paths, number of editable text labels, embedded raster images (always 0), PDF size and path. |
| **Close** | Closes the dialog without exporting. |

Three recommended defaults are fixed in the window and shown as text only (no checkboxes): **background `auto`** (follow PyMOL's current background and opacity), **labels as real editable PDF text**, and **height follows the viewport aspect ratio when Width changes**. To override background, label text mode or height, use the command-line options `background=`, `editable_text=` or `height=` described above.

## Troubleshooting

- **"Vector tracing worker is missing" / "installation is incomplete"** - an old, partial or manually copied copy of this plugin (often a leftover `pymol_vector_pdf` folder) is still in PyMOL's startup directory. Open **Plugin -> Plugin Manager**, uninstall every existing Vector PDF Exporter entry, install the latest repository ZIP (`Code -> Download ZIP`), and restart PyMOL.
- **Upgrading from an older download** - keep only one copy. If another installed copy is detected, this version disables it for the current session where possible and prints a message in the PyMOL console; `pdf` and **File -> Export Image As -> PDF...** use the active copy. Remove the duplicate entry in Plugin Manager for a clean setup.

## Notes and limitations

- Editable text covers PyMOL `label` text with WinAnsi characters only (standard Helvetica, referenced not embedded). Chinese, Greek and other characters fall back to vector outlines. Labels hidden with `hide labels` are not emitted; labels occluded behind geometry in the viewport may appear as top-layer text in the PDF.
- Semi-transparency is reproduced with alpha bands in steps of 32 levels (about ±0.063 opacity error) traced as non-overlapping cutout layers; it is a vector approximation of the final RGBA render, not a per-object semantic layer system.
- Tracing is high fidelity but not pixel-exact: use `detail=ultra` for the closest colour/tonal match. Complex scenes and semi-transparent scenes produce more paths and take longer.
- Tested with PyMOL 3.2, Python 3.12 and VTracer 1.0.0 on Windows 10 x64. PyMOL 2.x is not tested.

## License

MIT License - see [LICENSE](LICENSE). The plugin ZIP bundles the VTracer runtime; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for its license.
