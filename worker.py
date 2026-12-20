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
import types
from pathlib import Path

RESULT_PREFIX = "PYMOL_VECTOR_PDF_RESULT "
ERROR_PREFIX = "PYMOL_VECTOR_PDF_ERROR "


def _ensure_package_on_path() -> None:
    """Make this directory importable as ``pymol_vector_pdf``.

    A GitHub "Download ZIP" archive installs the plugin under a directory named
    ``<repository>-<branch>`` (for example ``PyMOL-Vector-PDF-main``), and
    PyMOL's Plugin Manager keeps that folder name. Register the current folder
    explicitly as the canonical package so the worker always imports its own
    modules (including the bundled VTracer runtime), regardless of the folder
    name or of any other copy of the plugin installed in the environment.
    """
    package_dir = Path(__file__).resolve().parent
    parent_dir = str(package_dir.parent)
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)

    existing = sys.modules.get("pymol_vector_pdf")
    existing_file = getattr(existing, "__file__", None) if existing is not None else None
    if existing_file:
        try:
            if Path(existing_file).resolve().parent == package_dir:
                return
        except OSError:
            pass

    for name in [
        n for n in sys.modules if n == "pymol_vector_pdf" or n.startswith("pymol_vector_pdf.")
    ]:
        sys.modules.pop(name, None)

    package = types.ModuleType("pymol_vector_pdf")
    package.__path__ = [str(package_dir)]  # type: ignore[attr-defined]
    package.__package__ = "pymol_vector_pdf"
    package.__file__ = str(package_dir / "__init__.py")
    sys.modules["pymol_vector_pdf"] = package


_TRANSPARENCY_SETTINGS = (
    "cartoon_transparency",
    "cartoon_ring_transparency",
    "stick_transparency",
    "sphere_transparency",
    "transparency",
    "ribbon_transparency",
    "nonbonded_transparency",
)


def _scene_uses_transparency(cmd) -> bool:
    """Return True if any atom has a positive PyMOL transparency setting."""
    try:
        state = int(cmd.get_state()) or 1
    except Exception:
        state = 1
    fields = ", ".join(f"s.{name}" for name in _TRANSPARENCY_SETTINGS)
    rows: list = []
    try:
        cmd.iterate_state(state, "all", f"out.append(({fields},))", space={"out": rows})
    except Exception:
        return False
    for row in rows:
        values = row[0] if isinstance(row, tuple) and len(row) == 1 else row
        if not isinstance(values, (tuple, list)):
            values = (values,)
        for value in values:
            try:
                if float(value) > 1e-6:
                    return True
            except (TypeError, ValueError):
                continue
    return False


def _setting_on(value) -> bool:
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in ("1", "on", "true", "yes")


def _color_to_rgb(cmd, value) -> tuple[int, int, int] | None:
    if value is None:
        return None
    text = str(value).strip()
    low = text.lower()
    try:
        if low.startswith("0x") and len(text) == 8:
            return tuple(int(text[i:i + 2], 16) for i in (2, 4, 6))  # type: ignore[return-value]
        if low.startswith("#") and len(text) == 7:
            return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]
    except ValueError:
        return None
    try:
        rgb = cmd.get_color_tuple(text)
    except Exception:
        rgb = None
    if rgb is None or len(rgb) < 3:
        return None
    return tuple(  # type: ignore[return-value]
        max(0, min(255, int(round(float(channel) * 255.0)))) for channel in rgb[:3]
    )


def _background_rect_color(cmd, bg_mode: str, bg_color: str | None) -> tuple[int, int, int] | None:
    """Colour for an opaque background rectangle in alpha-preserving exports."""
    if bg_mode == "opaque":
        return _color_to_rgb(cmd, bg_color) or (255, 255, 255)
    if bg_mode == "transparent":
        return None
    # bg_mode == "current": follow the session's opaque_background and bg_rgb.
    try:
        opaque = _setting_on(cmd.get("opaque_background"))
    except Exception:
        opaque = True
    if not opaque:
        return None
    try:
        color = _color_to_rgb(cmd, cmd.get("bg_rgb"))
    except Exception:
        color = None
    return color or (255, 255, 255)


def _render_from_session(
    request: dict,
) -> tuple[list, str | None, bool, tuple[int, int, int] | None]:
    """Render the saved PyMOL session in this headless child process.

    When editable text labels are requested, visible labels are collected as
    real PDF text objects first and then hidden for the raster pass so they
    are not duplicated as traced outlines. If labels cannot be represented as
    text (for example CJK/Greek characters), they stay visible in the raster
    pass and are traced as outlines; the fallback reason is returned.

    When the scene uses semi-transparency (cartoon/stick/sphere/surface/ribbon
    transparency settings), the scene is always rendered as RGBA on a
    transparent page to capture real per-pixel alpha. An opaque requested
    background becomes a PDF background rectangle behind the translucent
    vector paths.

    Returns ``(text_labels, label_fallback, preserve_alpha, background_fill)``.
    """
    import pymol
    from pymol import cmd

    pymol.finish_launching(["pymol", "-cq"])
    cmd.load(str(request["session"]))
    bg_mode = request.get("bg_mode", "current")
    preserve_alpha = _scene_uses_transparency(cmd)
    background_fill: tuple[int, int, int] | None = None
    if preserve_alpha:
        background_fill = _background_rect_color(cmd, bg_mode, request.get("bg_color"))
        # Capture real alpha from PyMOL instead of pre-blending against a bg.
        cmd.set("opaque_background", "off")
    elif bg_mode == "opaque":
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
    return text_labels, fallback, preserve_alpha, background_fill


def run(request: dict) -> dict:
    _ensure_package_on_path()

    from pymol_vector_pdf.pdf import build_pdf
    from pymol_vector_pdf.tracer import trace_png_to_paths, trace_rgba_alpha_to_paths

    png_path = Path(request["png"])
    text_labels: list = []
    label_fallback: str | None = None
    preserve_alpha = False
    background_fill: tuple[int, int, int] | None = None
    if request.get("session"):
        text_labels, label_fallback, preserve_alpha, background_fill = _render_from_session(request)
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
    if preserve_alpha:
        paths = trace_rgba_alpha_to_paths(png_path, svg_path, detail=detail, alpha_step=32)
    else:
        paths = trace_png_to_paths(png_path, svg_path, detail=detail)
    result = build_pdf(
        paths,
        width_px=width_px,
        height_px=height_px,
        dpi=dpi,
        title=title,
        supersample=supersample,
        text_labels=text_labels,
        background_color=background_fill,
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
        "transparency": preserve_alpha,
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
