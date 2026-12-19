# -*- coding: utf-8 -*-
"""Crash-isolated vector tracing worker.

This script is launched in a child Python process by
``export_vector_pdf(..., isolated=True)``. Keeping the native VTracer runtime
out of the interactive PyMOL process means a native tracer fault can never
terminate PyMOL: the parent only observes a non-zero exit code and reports a
normal error dialog instead.

Protocol
--------
``python worker.py request.json``

For PyMOL exports, ``request.json`` also carries ``session`` (a ``.pse`` file),
``render_width``, ``render_height``, ``ray``, ``bg_mode`` and ``bg_color``: the
worker starts PyMOL headlessly, restores the session, renders the PNG and only
then runs VTracer. The interactive PyMOL GUI therefore never calls OpenGL
readback or the native tracer itself, eliminating the native crash paths.

On success the worker writes the PDF and prints one line
``PYMOL_VECTOR_PDF_RESULT {json}`` and exits 0.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

RESULT_PREFIX = "PYMOL_VECTOR_PDF_RESULT "
ERROR_PREFIX = "PYMOL_VECTOR_PDF_ERROR "


def _ensure_package_on_path() -> None:
    # When this file lives inside PyMOL's startup directory, the parent of the
    # package folder makes ``import pymol_vector_pdf`` resolve to the drop-in
    # copy (including the bundled VTracer runtime). The same holds for src/.
    package_dir = Path(__file__).resolve().parent
    parent_dir = str(package_dir.parent)
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)


def _render_from_session(request: dict) -> tuple[list, str | None]:
    """Render the saved PyMOL session in this headless child process.

    When editable text labels are requested, visible labels are collected as
    real PDF text objects first and then hidden for the raster pass so they
    are not duplicated as traced outlines. If labels cannot be represented as
    text (for example CJK/Greek characters), they stay visible in the raster
    pass and are traced as outlines; the fallback reason is returned.
    """
    import pymol
    from pymol import cmd

    pymol.finish_launching(["pymol", "-cq"])
    cmd.load(str(request["session"]))
    bg_mode = request.get("bg_mode", "current")
    if bg_mode == "opaque":
        cmd.set("bg_rgb", request["bg_color"])
        cmd.set("opaque_background", "on")
    elif bg_mode == "transparent":
        cmd.set("opaque_background", "off")

    text_labels: list = []
    fallback: str | None = None
    if request.get("editable_text"):
        from pymol_vector_pdf.labels import collect_text_labels

        text_labels, fallback = collect_text_labels(
            cmd,
            width=int(request["width"]),
            height=int(request["height"]),
        )
        if text_labels:
            try:
                cmd.hide("labels", "all")
            except Exception:
                # If labels cannot be hidden, do not risk duplicate labels:
                # fall back to tracing everything as outlines.
                text_labels = []
                fallback = (
                    "Could not hide PyMOL labels for the raster pass; "
                    "labels were kept as vector outlines."
                )

    cmd.png(
        str(request["png"]),
        width=int(request["render_width"]),
        height=int(request["render_height"]),
        dpi=float(request["dpi"]),
        ray=1 if int(request.get("ray", 0)) else 0,
        quiet=1,
    )
    return text_labels, fallback


def run(request: dict) -> dict:
    _ensure_package_on_path()

    from pymol_vector_pdf.pdf import build_pdf
    from pymol_vector_pdf.tracer import trace_png_to_paths

    png_path = Path(request["png"])
    text_labels: list = []
    label_fallback: str | None = None
    if request.get("session"):
        text_labels, label_fallback = _render_from_session(request)
    pdf_path = Path(request["pdf"])
    svg_path = Path(request["svg"])
    width_px = int(request["width"])
    height_px = int(request["height"])
    dpi = float(request["dpi"])
    supersample = int(request.get("supersample", 1))
    detail = str(request.get("detail", "fine"))
    title = request.get("title") or pdf_path.stem

    if not png_path.is_file():
        raise FileNotFoundError(f"Rendered PNG not found: {png_path}")
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    paths = trace_png_to_paths(png_path, svg_path, detail=detail)
    result = build_pdf(
        paths,
        width_px=width_px,
        height_px=height_px,
        dpi=dpi,
        title=title,
        supersample=supersample,
        text_labels=text_labels,
    )

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = pdf_path.with_name(f".{pdf_path.name}.{os.getpid()}.worker.tmp")
    try:
        tmp_path.write_bytes(result.data)
        os.replace(tmp_path, pdf_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    return {
        "path_count": result.path_count,
        "text_count": result.text_count,
        "label_fallback": label_fallback,
        "pdf_bytes": len(result.data),
        "page_width_pt": result.page_width_pt,
        "page_height_pt": result.page_height_pt,
    }


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(ERROR_PREFIX + "worker expects exactly one request JSON path", flush=True)
        return 2
    try:
        request = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        result = run(request)
    except Exception as exc:  # report a structured failure to the parent
        traceback.print_exc()
        print(ERROR_PREFIX + f"{type(exc).__name__}: {exc}", flush=True)
        return 1
    print(RESULT_PREFIX + json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
