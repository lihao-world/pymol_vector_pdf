# -*- coding: utf-8 -*-
"""PNG to vector-path tracing built on VTracer."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .pdf import VectorPath, parse_hex_color


@dataclass(frozen=True)
class DetailPreset:
    """Tunable subset of VTracer options exposed as ``detail=...``."""

    name: str
    filter_speckle: int
    color_precision: int
    layer_difference: int
    corner_threshold: int
    length_threshold: int
    splice_threshold: int
    max_iterations: int
    path_precision: int
    summary: str
    # RGB tonal grid (1 = off, 8 = steps of 8, 4 = steps of 4, 2 = steps of 2).
    # A pre-pass rounds each channel to this grid (unbiased) so VTracer sees
    # discrete tonal bands instead of a smooth gradient it would collapse into
    # one average-colour path. Fill colours are snapped back to the same grid.
    color_step: int = 1


DETAIL_PRESETS: Mapping[str, DetailPreset] = {
    "compact": DetailPreset(
        name="compact",
        filter_speckle=4,
        color_precision=8,
        layer_difference=24,
        corner_threshold=60,
        length_threshold=5,
        splice_threshold=45,
        max_iterations=10,
        path_precision=2,
        summary="Fewest paths and smallest files; still keeps discrete tonal bands.",
        color_step=8,
    ),
    "balanced": DetailPreset(
        name="balanced",
        filter_speckle=2,
        color_precision=8,
        layer_difference=16,
        corner_threshold=60,
        length_threshold=4,
        splice_threshold=45,
        max_iterations=10,
        path_precision=3,
        summary="Smaller files while preserving shading bands and readable details.",
        color_step=8,
    ),
    "fine": DetailPreset(
        name="fine",
        filter_speckle=1,
        color_precision=8,
        layer_difference=8,
        corner_threshold=60,
        length_threshold=4,
        splice_threshold=45,
        max_iterations=10,
        path_precision=3,
        summary="Recommended default: colour-stable tracing with smooth shading bands and fine detail.",
        color_step=4,
    ),
    "ultra": DetailPreset(
        name="ultra",
        filter_speckle=0,
        color_precision=8,
        layer_difference=2,
        corner_threshold=60,
        length_threshold=4,
        splice_threshold=45,
        max_iterations=10,
        path_precision=3,
        summary="Maximum fidelity with the densest colour layers; largest files and slowest tracing.",
        color_step=2,
    ),
}

DETAIL_NAMES = tuple(DETAIL_PRESETS.keys())


def normalize_detail(detail: str) -> str:
    """Validate and normalize a detail preset name."""
    key = str(detail).strip().lower()
    if key not in DETAIL_PRESETS:
        expected = ", ".join(DETAIL_NAMES)
        raise ValueError(f"Unknown detail preset {detail!r}; expected one of: {expected}")
    return key


def _import_bundled_vtracer():
    """Load the vendored Windows x86-64 VTracer runtime (CPython 3.8+)."""
    from ._vendor import vtracer as bundled  # type: ignore

    if not hasattr(bundled, "Config"):
        raise ImportError("bundled vtracer module has no Config API")
    return bundled


def _import_external_vtracer():
    """Load a separately installed ``vtracer`` package."""
    import vtracer  # type: ignore

    if not hasattr(vtracer, "Config"):
        raise ImportError("installed vtracer has no Config API (vtracer>=1.0.0 required)")
    return vtracer


def _import_vtracer():
    """Return the tracer backend: bundled runtime first, pip package as fallback.

    The release ZIP bundles VTracer 1.0.0 for 64-bit Windows (cp38-abi3), so
    extracting the plugin folder into PyMOL's startup directory needs no extra
    pip install. On other platforms, or if the bundled binary cannot be loaded,
    an installed ``vtracer>=1.0.0`` package is used instead.
    """
    bundled_error: Exception | None = None
    try:
        return _import_bundled_vtracer()
    except Exception as exc:  # ImportError, OSError (wrong platform/ABI), ...
        bundled_error = exc

    try:
        return _import_external_vtracer()
    except Exception as external_error:
        raise RuntimeError(
            "No usable VTracer backend was found. The bundled Windows x86-64 runtime "
            f"could not be loaded ({bundled_error}); the external 'vtracer' package "
            f"is also unavailable ({external_error}). Install vtracer into the same "
            f"Python environment as PyMOL with:\n  {sys.executable} -m pip install vtracer"
        ) from external_error


def build_vtracer_config(detail: str = "balanced"):
    """Create a VTracer ``Config`` for the requested detail preset."""
    vtracer = _import_vtracer()
    preset = DETAIL_PRESETS[normalize_detail(detail)]
    try:
        config = vtracer.Config()
    except AttributeError as exc:  # pragma: no cover - old VTracer release
        raise RuntimeError(
            "Unsupported VTracer version: the 'Config' API is required (vtracer>=1.0.0)."
        ) from exc

    # Keep the vector output predictable: smooth cubic splines, stacked colour
    # layers, no palette reduction unless explicitly encoded in the preset.
    config.clustering = "color-cluster"
    config.hierarchical = "stacked"
    config.mode = "spline"
    config.filter_speckle = preset.filter_speckle
    config.color_precision = preset.color_precision
    config.layer_difference = preset.layer_difference
    config.corner_threshold = preset.corner_threshold
    config.length_threshold = preset.length_threshold
    config.splice_threshold = preset.splice_threshold
    config.max_iterations = preset.max_iterations
    config.path_precision = preset.path_precision
    return config


def _trace_quantized(png_path: Path, svg_path: Path, preset: DetailPreset) -> int:
    """Trace *png_path* into *svg_path*, pre-quantising to the preset's tonal grid.

    Returns the applied colour step (1 when quantisation was skipped or
    unsupported, in which case the original PNG is traced unchanged).
    """
    from .quantize import UnsupportedPngError, quantize_png

    source = png_path
    applied_step = 1
    quantized_path = svg_path.with_name(f".{svg_path.stem}.quant.png")
    try:
        if preset.color_step > 1:
            try:
                quantize_png(png_path, quantized_path, preset.color_step)
            except (UnsupportedPngError, OSError, ValueError):
                source = png_path
                applied_step = 1
            else:
                source = quantized_path
                applied_step = preset.color_step
        config = build_vtracer_config(preset.name)
        config.convert_file(str(source), str(svg_path))
    finally:
        if quantized_path.exists():
            try:
                quantized_path.unlink()
            except OSError:
                pass
    if not svg_path.is_file() or svg_path.stat().st_size == 0:
        raise RuntimeError("VTracer did not produce an SVG output file")
    return applied_step


def trace_png_to_svg(png_path: str | Path, svg_path: str | Path, detail: str = "balanced") -> Path:
    """Vectorize ``png_path`` into an SVG file using VTracer.

    Before tracing, the image is quantised to the preset's tonal grid (see
    :mod:`pymol_vector_pdf.quantize`) so smooth gradients become real bands
    VTracer can trace instead of being collapsed into one average-colour path.
    """
    png_path = Path(png_path)
    svg_path = Path(svg_path)
    if not png_path.is_file():
        raise FileNotFoundError(f"Rendered image not found: {png_path}")
    preset = DETAIL_PRESETS[normalize_detail(detail)]
    _trace_quantized(png_path, svg_path, preset)
    return svg_path


def trace_png_to_paths(
    png_path: str | Path, svg_path: str | Path, detail: str = "fine"
) -> list[VectorPath]:
    """Trace *png_path* and return colour-snapped :class:`VectorPath` objects.

    This is the high-level entry used by the export pipeline: it combines the
    quantised trace with snapping VTracer's fills back onto the quantisation
    grid, which removes VTracer's ~1-level downward colour rounding.
    """
    png_path = Path(png_path)
    svg_path = Path(svg_path)
    if not png_path.is_file():
        raise FileNotFoundError(f"Rendered image not found: {png_path}")
    preset = DETAIL_PRESETS[normalize_detail(detail)]
    applied_step = _trace_quantized(png_path, svg_path, preset)
    return svg_file_to_paths(svg_path, color_step=applied_step)


def parse_vtracer_svg(svg_text: str, color_step: int = 1) -> list[VectorPath]:
    """Extract painted ``VectorPath`` objects from VTracer's SVG output.

    VTracer emits a flat list of ``<path d="..." fill="#rrggbb"/>`` elements in
    painter's order. Elements are kept in document order so the stacking and
    occlusion of the original render are preserved exactly. When *color_step*
    > 1, fills are snapped to that tonal grid (matching the quantised input).
    """
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        raise ValueError(f"VTracer produced invalid SVG: {exc}") from exc

    paths: list[VectorPath] = []
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1]
        if tag != "path":
            continue
        d = (element.attrib.get("d") or "").strip()
        if not d:
            continue
        fill = (element.attrib.get("fill") or "").strip()
        if fill.lower() in ("none", "transparent"):
            continue
        if not fill:
            fill = "#000000"

        for unsupported in ("transform", "clip-path", "mask", "filter"):
            if element.attrib.get(unsupported):
                raise ValueError(
                    f"Unsupported SVG path attribute {unsupported!r} in VTracer output"
                )
        for opacity_key in ("opacity", "fill-opacity"):
            opacity = element.attrib.get(opacity_key)
            if opacity is not None:
                try:
                    opacity_value = float(opacity)
                except ValueError:
                    opacity_value = 0.0
                if opacity_value < 0.999:
                    raise ValueError(
                        "Semi-transparent SVG paths are not supported by VTracer output"
                    )

        even_odd = element.attrib.get("fill-rule", "").strip().lower() == "evenodd"
        try:
            color = parse_hex_color(fill)
        except ValueError as exc:
            raise ValueError(f"Unsupported SVG fill colour in VTracer output: {fill!r}") from exc
        if color_step > 1:
            from .quantize import quantize_channel

            def snap(value: int) -> int:
                # On a step-2 grid VTracer turns pure white 255 into 254, which
                # is itself on the grid; restore it so white never darkens.
                if color_step == 2 and value == 254:
                    return 255
                return quantize_channel(value, color_step)

            color = tuple(snap(c) for c in color)  # type: ignore[assignment]

        paths.append(VectorPath(d=d, fill=color, even_odd=even_odd))

    return paths


def svg_file_to_paths(svg_path: str | Path, color_step: int = 1) -> list[VectorPath]:
    """Read an SVG file and return its filled vector paths."""
    text = Path(svg_path).read_text(encoding="utf-8")
    return parse_vtracer_svg(text, color_step=color_step)
