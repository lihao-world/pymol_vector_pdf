# -*- coding: utf-8 -*-
"""Inspect a PDF and verify that it is vector-only (no embedded raster images).

Requires PyMuPDF (``pip install pymupdf``). This is a diagnostic helper, not a
runtime dependency of the plugin.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def open_pymupdf():
    try:
        import pymupdf  # type: ignore

        return pymupdf
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore

            return pymupdf
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "PyMuPDF is required for this helper. Install it with: "
                f"{sys.executable} -m pip install pymupdf"
            ) from exc


def inspect_pdf(path: Path) -> dict:
    pymupdf = open_pymupdf()
    if not path.is_file():
        raise FileNotFoundError(path)
    doc = pymupdf.open(str(path))
    pages = []
    total_images = 0
    total_drawings = 0
    for page in doc:
        images = len(page.get_images(full=True))
        drawings = len(page.get_drawings())
        fonts = len(page.get_fonts(full=True))
        total_images += images
        total_drawings += drawings
        pages.append(
            {
                "page": page.number + 1,
                "width_pt": round(page.rect.width, 3),
                "height_pt": round(page.rect.height, 3),
                "raster_images": images,
                "vector_paths": drawings,
                "fonts": fonts,
            }
        )
    report = {
        "file": str(path.resolve()),
        "size_bytes": path.stat().st_size,
        "format": doc.metadata.get("format", ""),
        "title": doc.metadata.get("title", ""),
        "producer": doc.metadata.get("producer", ""),
        "page_count": doc.page_count,
        "raster_images": total_images,
        "vector_paths": total_drawings,
        "vector_only": total_images == 0 and total_drawings > 0,
        "pages": pages,
    }
    doc.close()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", nargs="+", help="PDF file(s) to inspect")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(argv)

    reports = [inspect_pdf(Path(item)) for item in args.pdf]
    if args.json:
        print(json.dumps(reports, indent=2, ensure_ascii=False))
    else:
        for report in reports:
            status = "VECTOR-ONLY" if report["vector_only"] else "CHECK"
            print(f"{report['file']}")
            print(
                f"  [{status}] {report['page_count']} page(s), "
                f"{report['size_bytes'] / 1024:.1f} KiB, "
                f"raster_images={report['raster_images']}, "
                f"vector_paths={report['vector_paths']}"
            )
            for page in report["pages"]:
                print(
                    f"  page {page['page']}: {page['width_pt']} x {page['height_pt']} pt, "
                    f"images={page['raster_images']}, paths={page['vector_paths']}, "
                    f"fonts={page['fonts']}"
                )
            if report["title"]:
                print(f"  title: {report['title']}")
    return 0 if all(report["vector_only"] for report in reports) else 2


if __name__ == "__main__":
    raise SystemExit(main())
