# -*- coding: utf-8 -*-
"""Editable PDF text labels extracted from the current PyMOL scene.

PyMOL draws atom/object labels directly into the rendered pixels, so the
default VTracer pipeline turns them into filled outlines. That looks right but
is not editable in vector editors. This module reads the effective label
settings from PyMOL (text, colour, size, font id, 2D offset), projects the
label anchor with the current camera matrix and prepares real PDF text objects.

Only characters representable in WinAnsi (cp1252) can be written with the
standard Helvetica PDF fonts. If any visible label uses other characters (for
example CJK or Greek), :func:`collect_text_labels` returns an empty list and a
human-readable fallback reason; the caller then leaves the labels visible in
the raster pass so they are traced as outlines instead of being lost.
"""

from __future__ import annotations

import math
from typing import Any

from .pdf import RGB, TextLabel

_WINANSI = "cp1252"
_DEFAULT_LABEL_SIZE = 14.0
_DEFAULT_LABEL_POSITION = (0.0, 0.0, 1.75)
_CAP_HEIGHT_RATIO = 0.718  # Helvetica cap height (718/1000 em)

# Default PDF label colour when the user has not set label_color anywhere.
DEFAULT_LABEL_FILL: RGB = (0, 0, 0)
# Values PyMOL returns when no explicit label colour is configured.
_INVALID_LABEL_COLOR_NAMES = frozenset({"", "default", "front", "none", "-1", "auto"})


def _resolve_label_setting_color(cmd: Any, value: Any) -> RGB | None:
    """Resolve an explicit label colour; return None for PyMOL's default sentinels."""
    if value is None:
        return None
    if isinstance(value, str) and value.strip().lower() in _INVALID_LABEL_COLOR_NAMES:
        return None
    return _resolve_color(cmd, value)

# PyMOL label_offset behaviour (measured against PyMOL 3.2 at 480 px height):
# pixels per unit label_position, scaled by label_size / 24 and height / 480.
# Within [-1, 1] the x/y slopes differ; beyond +/-1 both add 11.5 px per unit.
_OFFSET_X_INNER = 47.0
_OFFSET_Y_INNER = 17.0
_OFFSET_OUTER = 11.5


def encode_winansi(text: str) -> bytes | None:
    """Return cp1252 bytes for *text*, or ``None`` if it is not representable."""
    if not text or "\n" in text or "\r" in text or "\t" in text:
        return None
    for char in text:
        if ord(char) < 32 or ord(char) == 127:
            return None
    try:
        return text.encode(_WINANSI)
    except UnicodeEncodeError:
        return None


def label_font_style(font_id: Any) -> str:
    """Map PyMOL's ``label_font_id`` to a PDF font style."""
    try:
        fid = int(font_id)
    except (TypeError, ValueError):
        return "regular"
    if fid == 6:
        return "bold"
    if fid == 7:
        return "italic"
    if fid == 8:
        return "bolditalic"
    return "regular"


def project_point(
    view: Any, point: tuple[float, float, float], width: int, height: int
) -> tuple[float, float] | None:
    """Project a model-space point to logical pixel coordinates (top-left origin).

    Uses PyMOL's 18-value ``cmd.get_view()`` matrix: the first 9 values are the
    column-major rotation from model to camera space, 9-11 are the camera-space
    origin, 12-14 the model-space origin. A positive ``view[17]`` selects an
    orthoscopic view whose height is ``view[17]`` Angstrom; a negative value
    with magnitude > 1 is a perspective field of view in degrees.
    """
    v = [float(x) for x in view]
    if len(v) < 18 or width <= 0 or height <= 0:
        return None
    x, y, z = (float(c) for c in point)
    relx = x - v[12]
    rely = y - v[13]
    relz = z - v[14]
    # R (column-major in view[0:9]) applied to the model-space offset.
    cam_x = v[0] * relx + v[3] * rely + v[6] * relz + v[9]
    cam_y = v[1] * relx + v[4] * rely + v[7] * relz + v[10]
    cam_z = v[2] * relx + v[5] * rely + v[8] * relz + v[11]
    depth = -cam_z
    if depth <= 1e-6:
        return None
    fov_or_ortho = v[17]
    if fov_or_ortho > 0:
        # Orthoscopic view: view[17] is PyMOL's orthoscopic scale parameter
        # (positive, compared to the negative field-of-view value), so the
        # projection is independent of depth.
        focal = 0.5 * height / fov_or_ortho
        px = width / 2.0 + focal * cam_x
        py = height / 2.0 - focal * cam_y
    elif fov_or_ortho < -1.0:
        focal = 0.5 * height / math.tan(math.radians(abs(fov_or_ortho)) / 2.0)
        px = width / 2.0 + focal * cam_x / depth
        py = height / 2.0 - focal * cam_y / depth
    elif fov_or_ortho < 0:
        focal = 0.5 * height / abs(fov_or_ortho)
        px = width / 2.0 + focal * cam_x / depth
        py = height / 2.0 - focal * cam_y / depth
    else:
        return None
    return px, py


def label_offset_px(
    label_position: Any, unit_px: float
) -> tuple[float, float]:
    """Return the 2D screen offset (logical px) produced by ``label_position``.

    ``unit_px`` is the effective label size in logical pixels
    (``label_size * height / 480``). The third component only affects depth and
    is ignored here, matching PyMOL's viewport label placement.
    """
    try:
        pos = [float(c) for c in label_position]
    except (TypeError, ValueError):
        pos = list(_DEFAULT_LABEL_POSITION)
    while len(pos) < 2:
        pos.append(0.0)

    def axis(value: float, inner: float) -> float:
        magnitude = abs(value)
        if magnitude <= 1.0:
            shifted = inner * magnitude
        else:
            shifted = inner + _OFFSET_OUTER * (magnitude - 1.0)
        if value < 0:
            shifted = -shifted
        return shifted * unit_px / 24.0

    dx = axis(pos[0], _OFFSET_X_INNER)
    dy = -axis(pos[1], _OFFSET_Y_INNER)
    return dx, dy


def _resolve_color(cmd: Any, value: Any) -> RGB | None:
    """Resolve a PyMOL colour index, colour name or RGB tuple to 0-255 RGB."""
    if value is None:
        return None
    rgb: Any = value
    try:
        if isinstance(value, str):
            rgb = cmd.get_color_tuple(value)
        elif isinstance(value, (tuple, list)):
            rgb = value
        else:
            rgb = cmd.get_color_tuple(int(value))
    except Exception:
        return None
    if rgb is None or len(rgb) < 3:
        return None
    try:
        return tuple(  # type: ignore[return-value]
            max(0, min(255, int(round(float(channel) * 255.0)))) for channel in rgb[:3]
        )
    except (TypeError, ValueError):
        return None


_LABEL_ITER_EXPR = (
    "out.append((index,model,label,color,x,y,z,s.label_color,s.label_size,"
    "s.label_font_id,s.label_position,s.label_outline_color))"
)


def collect_text_labels(
    cmd: Any, *, width: int, height: int
) -> tuple[list[TextLabel], str | None]:
    """Collect visible labels as :class:`TextLabel` objects.

    Returns ``(labels, fallback_reason)``:

    * no visible labels -> ``([], None)``
    * all labels usable -> ``(labels, None)``
    * any label has characters outside WinAnsi -> ``([], reason)`` so the
      caller can keep labels in the traced raster (outline fallback).
    """
    try:
        state = int(cmd.get_state())
    except Exception:
        state = 1
    if state <= 0:
        state = 1
    rows: list[tuple[Any, ...]] = []
    try:
        cmd.iterate_state(state, "rep labels", _LABEL_ITER_EXPR, space={"out": rows})
    except Exception as exc:  # PyMOL API differences: keep labels as outlines
        return [], f"Could not read PyMOL labels ({exc}); labels were kept as vector outlines."

    if not rows:
        return [], None

    try:
        view = cmd.get_view()
    except Exception as exc:
        return [], f"Could not read the PyMOL camera ({exc}); labels were kept as vector outlines."

    try:
        default_size = float(cmd.get("label_size"))
    except Exception:
        default_size = _DEFAULT_LABEL_SIZE

    # label_size and label_font_id are object-state settings in PyMOL: values
    # set on an atom selection are not used by the renderer, so the object's
    # effective value (not s.label_size / s.label_font_id) is what matches the
    # rendered label. Cache per object to keep the loop cheap.
    object_size_cache: dict[str, float] = {}
    object_font_cache: dict[str, Any] = {}
    object_label_color_cache: dict[str, RGB | None] = {}

    def object_label_color(model_name: str) -> RGB | None:
        """Object/global explicit label colour (None for PyMOL's default)."""
        if model_name not in object_label_color_cache:
            try:
                obj_value = cmd.get("label_color", model_name)
            except Exception:
                obj_value = None
            object_label_color_cache[model_name] = _resolve_label_setting_color(cmd, obj_value)
        return object_label_color_cache[model_name]

    def object_size(model_name: str, fallback: float) -> float:
        if model_name not in object_size_cache:
            try:
                object_size_cache[model_name] = float(cmd.get("label_size", model_name))
            except Exception:
                object_size_cache[model_name] = fallback
        return object_size_cache[model_name]

    def object_font(model_name: str, fallback: Any) -> Any:
        if model_name not in object_font_cache:
            try:
                object_font_cache[model_name] = cmd.get("label_font_id", model_name)
            except Exception:
                object_font_cache[model_name] = fallback
        return object_font_cache[model_name]

    labels: list[TextLabel] = []
    for row in rows:
        try:
            (
                _index,
                model_name,
                text,
                atom_color,
                x,
                y,
                z,
                label_color,
                label_size,
                label_font,
                label_position,
                label_outline,
            ) = row
        except (TypeError, ValueError):
            continue
        text = "" if text is None else str(text)
        if not text.strip():
            continue
        encoded = encode_winansi(text)
        if encoded is None:
            return [], (
                f"Label {text!r} contains characters outside the Western European "
                "WinAnsi character set; all labels were kept as vector outlines. "
                "Set editable_text=0 to silence this notice."
            )
        projected = project_point(view, (float(x), float(y), float(z)), width, height)
        if projected is None:
            continue
        try:
            fallback_size = float(label_size) if label_size is not None else default_size
        except (TypeError, ValueError):
            fallback_size = default_size
        size = object_size(str(model_name), fallback_size)
        if size <= 0:
            continue
        unit_px = size * height / 480.0
        dx, dy = label_offset_px(
            label_position if label_position is not None else _DEFAULT_LABEL_POSITION,
            unit_px,
        )
        # Label colour rule: if the user configured label_color (selection/atom,
        # object or global), use that exact colour unchanged; if it was never
        # set, use black. The atom colour and PyMOL's viewport brightness lift
        # are deliberately not applied here.
        explicit = _resolve_label_setting_color(cmd, label_color)
        if explicit is None:
            explicit = object_label_color(str(model_name))
        if explicit is None:
            try:
                global_value = cmd.get("label_color")
            except Exception:
                global_value = None
            explicit = _resolve_label_setting_color(cmd, global_value)
        fill = explicit if explicit is not None else DEFAULT_LABEL_FILL
        outline = _resolve_color(cmd, label_outline)
        labels.append(
            TextLabel(
                text=text,
                x=projected[0] + dx,
                y=projected[1] + dy,
                font_size=unit_px,
                fill=fill,
                outline=outline,
                font=label_font_style(object_font(str(model_name), label_font)),
                line_width=(unit_px * 0.05 if outline is not None else 0.0),
            )
        )
    return labels, None


def helvetica_cap_height(font_size_px: float) -> float:
    """Cap height in pixels for a Helvetica text of *font_size_px* pixels."""
    return font_size_px * _CAP_HEIGHT_RATIO
