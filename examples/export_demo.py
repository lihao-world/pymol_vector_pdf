# -*- coding: utf-8 -*-
"""Minimal headless example: export a rainbow ubiquitin cartoon as vector PDF.

Run from a source checkout with PyMOL available:

    .venv\\Scripts\\python.exe examples\\export_demo.py [output.pdf]

or inside a headless PyMOL session started from this checkout:

    pymol -cq examples/export_demo.py

The script launches PyMOL headlessly, loads the bundled 1UBQ structure, sets a
publication-style cartoon, exports a vector PDF with the plugin defaults
(viewport rendering, fine detail, editable labels, viewport-matched height) and
prints the export summary.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "output",
        nargs="?",
        default=str(Path.cwd() / "ubiquitin_vector.pdf"),
        help="Output PDF path (default: ./ubiquitin_vector.pdf)",
    )
    parser.add_argument("--width", type=int, default=2400, help="Logical width in pixels (default: 2400)")
    parser.add_argument(
        "--height",
        type=int,
        default=0,
        help="Logical height in pixels; 0 (default) matches the current PyMOL viewport aspect ratio",
    )
    parser.add_argument("--dpi", type=float, default=300, help="PDF resolution (default: 300)")
    parser.add_argument(
        "--detail",
        default="fine",
        choices=["compact", "balanced", "fine", "ultra"],
        help="Tracing fidelity preset (default: fine)",
    )
    parser.add_argument("--supersample", type=int, default=1, choices=[1, 2, 3], help="Render/trace supersampling (default: 1)")
    parser.add_argument("--background", default="white", help="Background colour or 'auto' (default: white)")
    parser.add_argument("--ray", action="store_true", help="Use the ray tracer instead of the viewport renderer")
    parser.add_argument(
        "--outline-labels",
        action="store_true",
        help="Trace labels as vector outlines instead of editable PDF text",
    )
    parser.add_argument("--keep-work", action="store_true", help="Keep intermediate PNG/SVG next to the PDF")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))

    import pymol  # noqa: E402
    from pymol import cmd  # noqa: E402

    from pymol_vector_pdf import export_vector_pdf  # noqa: E402

    pymol.finish_launching(["pymol", "-cq"])
    cmd.load(str(HERE / "data" / "1UBQ.pdb"), "ubiquitin")
    cmd.hide("everything")
    cmd.show("cartoon", "ubiquitin")
    cmd.spectrum("count", "rainbow", "ubiquitin", byres=1)
    cmd.set("ray_shadows", 0)
    cmd.set("antialias", 2)
    cmd.bg_color("white")
    cmd.set("opaque_background", "on")
    cmd.orient("ubiquitin")
    cmd.zoom("ubiquitin", 2)

    result = export_vector_pdf(
        args.output,
        width=args.width,
        height=args.height or None,  # None/0 = auto from the current PyMOL viewport aspect
        dpi=args.dpi,
        detail=args.detail,
        supersample=args.supersample,
        background=args.background,
        ray=args.ray,
        editable_text=not args.outline_labels,
        keep_work=args.keep_work,
    )
    print(result.summary())
    try:
        cmd.quit()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
