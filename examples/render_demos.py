# -*- coding: utf-8 -*-
"""Render the showcase molecules and export them with the plugin.

Run inside the project's virtual environment:

    .venv\\Scripts\\python.exe examples\\render_demos.py

Outputs:
    examples/output/*.pdf          vector PDFs produced by the plugin
    docs/assets/*.jpg / *.png      raster previews of those PDFs for the README
    examples/output/raw/*.png      original PyMOL raster renders (for comparison)

Preview generation needs Pillow and PyMuPDF (dev dependencies); the PDF exports
themselves only need PyMOL, vtracer and the plugin.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import pymol  # noqa: E402
from pymol import cmd  # noqa: E402

import pymol_vector_pdf  # noqa: E402,F401  (registers vector_pdf)

DATA = ROOT / "examples" / "data"
OUT = ROOT / "examples" / "output"
RAW = OUT / "raw"
ASSETS = ROOT / "docs" / "assets"


def setup_cartoon() -> None:
    cmd.reinitialize()
    cmd.load(str(DATA / "1UBQ.pdb"), "ubiquitin")
    cmd.hide("everything")
    cmd.show("cartoon", "ubiquitin")
    cmd.spectrum("count", "rainbow", "ubiquitin", byres=1)
    cmd.set("ray_shadows", 0)
    cmd.set("antialias", 2)
    cmd.bg_color("white")
    cmd.set("opaque_background", "on")
    cmd.orient("ubiquitin")
    cmd.zoom("ubiquitin", 2)


def setup_hemoglobin() -> None:
    cmd.reinitialize()
    cmd.load(str(DATA / "4HHB.pdb"), "hemoglobin")
    cmd.hide("everything")
    cmd.show("cartoon", "hemoglobin")
    cmd.color("salmon", "chain A")
    cmd.color("skyblue", "chain B")
    cmd.color("palegreen", "chain C")
    cmd.color("lightorange", "chain D")
    cmd.show("sticks", "resn HEM")
    cmd.show("spheres", "resn HEM and elem Fe")
    cmd.set("stick_radius", 0.16)
    cmd.set("sphere_scale", 0.28)
    cmd.set("cartoon_fancy_helices", 1)
    cmd.set("ray_shadows", 0)
    cmd.set("antialias", 2)
    cmd.bg_color("white")
    cmd.set("opaque_background", "on")
    cmd.orient("hemoglobin")
    cmd.zoom("hemoglobin", 2)


def setup_sticks() -> None:
    cmd.reinitialize()
    cmd.load(str(DATA / "1CRN.pdb"), "crambin")
    cmd.hide("everything")
    cmd.show("sticks", "crambin")
    cmd.util.cbag("crambin")
    cmd.set("stick_radius", 0.18)
    cmd.set("ray_shadows", 0)
    cmd.set("antialias", 2)
    cmd.bg_color("white")
    cmd.orient("crambin")
    cmd.zoom("crambin", 2)


def setup_editable_labels() -> None:
    """Viewport render with residue labels exported as editable PDF text."""
    cmd.reinitialize()
    cmd.load(str(DATA / "1UBQ.pdb"), "ubiquitin")
    cmd.hide("everything")
    cmd.show("cartoon", "ubiquitin")
    cmd.spectrum("count", "rainbow", "ubiquitin", byres=1)
    cmd.set("ray_shadows", 0)
    cmd.set("antialias", 2)
    cmd.bg_color("white")
    cmd.set("opaque_background", "on")
    cmd.orient("ubiquitin")
    cmd.zoom("ubiquitin", 2)
    # Front-facing residues whose labels are visible in this orientation.
    cmd.label("resi 10 and name CA", '"Gly 10"')
    cmd.set("label_color", "red", "resi 10 and name CA")
    cmd.label("resi 20 and name CA", '"Asp 20"')
    cmd.set("label_color", "blue", "resi 20 and name CA")
    cmd.set("label_size", 20)
    cmd.set("label_font_id", 5)


def make_preview(pdf_path: Path, png_path: Path, *, dpi: int = 150, checker: bool = False) -> None:
    """Render a PDF page to a raster preview (only for README/README checks)."""
    try:
        import pymupdf
        from PIL import Image
    except ImportError as exc:  # pragma: no cover
        print(f"Skipping preview for {pdf_path.name}: {exc}")
        return

    doc = pymupdf.open(str(pdf_path))
    page = doc[0]
    pix = page.get_pixmap(dpi=dpi, alpha=checker)
    mode = "RGBA" if checker else "RGB"
    image = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
    if checker:
        tile = 24
        background = Image.new("RGBA", image.size, (244, 246, 249, 255))
        pixels = background.load()
        for y in range(image.height):
            for x in range(image.width):
                if ((x // tile) + (y // tile)) % 2:
                    pixels[x, y] = (222, 227, 234, 255)
        background.alpha_composite(image)
        image = background.convert("RGB")
    png_path.parent.mkdir(parents=True, exist_ok=True)
    if png_path.suffix.lower() in (".jpg", ".jpeg"):
        image.save(png_path, quality=92, subsampling=0, optimize=True)
    else:
        image.save(png_path, optimize=True)
    doc.close()
    print(f"Preview: {png_path.relative_to(ROOT)} ({png_path.stat().st_size / 1024:.1f} KiB)")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)

    pymol.finish_launching(["pymol", "-cq"])

    # 1) Ubiquitin cartoon, white background
    setup_cartoon()
    ubiquitin_pdf = OUT / "ubiquitin-cartoon.pdf"
    cmd.vector_pdf(
        str(ubiquitin_pdf),
        width=2400,
        height=1800,
        dpi=300,
        detail="balanced",
        background="white",
        ray=1,
        keep_work=1,
        quiet=1,
    )
    (OUT / "ubiquitin-cartoon_pymol.png").replace(RAW / "ubiquitin-cartoon_pymol.png")
    (OUT / "ubiquitin-cartoon_traced.svg").unlink()
    make_preview(ubiquitin_pdf, ASSETS / "ubiquitin-cartoon.jpg", dpi=150)

    # 2) Hemoglobin with heme groups, white background (README hero)
    setup_hemoglobin()
    hemoglobin_pdf = OUT / "hemoglobin-heme.pdf"
    cmd.vector_pdf(
        str(hemoglobin_pdf),
        width=3000,
        height=2250,
        dpi=300,
        detail="balanced",
        background="white",
        ray=1,
        keep_work=1,
        quiet=1,
    )
    (OUT / "hemoglobin-heme_pymol.png").replace(RAW / "hemoglobin-heme_pymol.png")
    (OUT / "hemoglobin-heme_traced.svg").unlink()
    make_preview(hemoglobin_pdf, ASSETS / "hemoglobin-heme.jpg", dpi=150)

    # 3) Crambin sticks, transparent background (preview on a checkerboard)
    setup_sticks()
    sticks_pdf = OUT / "crambin-sticks-transparent.pdf"
    cmd.vector_pdf(
        str(sticks_pdf),
        width=1800,
        height=1350,
        dpi=300,
        detail="balanced",
        background="transparent",
        ray=1,
        keep_work=1,
        quiet=1,
    )
    (OUT / "crambin-sticks-transparent_pymol.png").replace(RAW / "crambin-sticks-transparent_pymol.png")
    (OUT / "crambin-sticks-transparent_traced.svg").unlink()
    make_preview(sticks_pdf, ASSETS / "crambin-sticks-transparent.png", dpi=150, checker=True)

    # 4) Ubiquitin with residue labels written as real, editable PDF text
    setup_editable_labels()
    labels_pdf = OUT / "ubiquitin-editable-labels.pdf"
    cmd.vector_pdf(
        str(labels_pdf),
        width=2400,
        height=1800,
        dpi=300,
        detail="fine",
        background="white",
        ray=0,
        editable_text=1,
        keep_work=1,
        quiet=1,
    )
    (OUT / "ubiquitin-editable-labels_pymol.png").replace(RAW / "ubiquitin-editable-labels_pymol.png")
    (OUT / "ubiquitin-editable-labels_traced.svg").unlink()
    make_preview(labels_pdf, ASSETS / "ubiquitin-editable-labels.jpg", dpi=150)

    cmd.quit()
    print("Demo exports finished.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
