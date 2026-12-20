# -*- coding: utf-8 -*-
"""Minimal, dependency-free PDF 1.4 writer for filled vector paths and text.

The writer emits a single-page PDF containing path painting operators (``m``,
``l``, ``c``, ``h``, ``f``/``f*``) and, optionally, real text objects (``BT``/
``ET``/``Tj``) with standard WinAnsi Helvetica fonts. It deliberately has no
code path for XObjects or images, so every PDF it produces is vector-only
(paths + optionally editable text) by construction.
"""

from __future__ import annotations

import re
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from ._version import __version__

RGB = tuple[int, int, int]

_TOKEN_RE = re.compile(
    r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?"
)
_HEX6_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_HEX3_RE = re.compile(r"^#[0-9a-fA-F]{3}$")


@dataclass(frozen=True)
class VectorPath:
    """One filled path in pixel coordinates (origin at the top-left).

    ``opacity`` is the PDF fill alpha in [0, 1] (1.0 = fully opaque). Values
    below 1 use an ``/ExtGState`` with ``/ca`` and ``/CA``.
    """

    d: str
    fill: RGB
    even_odd: bool = False
    opacity: float = 1.0


@dataclass(frozen=True)
class TextLabel:
    """One editable PDF text object in logical pixel coordinates (top-left origin).

    ``x``/``y`` is the centre of the label, ``font_size`` and ``line_width``
    are in logical pixels (the same pixel space as ``width_px``/``height_px``).
    """

    text: str
    x: float
    y: float
    font_size: float
    fill: RGB = (0, 0, 0)
    outline: RGB | None = None
    font: str = "regular"  # regular | bold | italic | bolditalic
    line_width: float = 0.0


@dataclass(frozen=True)
class PdfBuildResult:
    """Result metadata for a generated PDF document."""

    data: bytes
    path_count: int
    page_width_pt: float
    page_height_pt: float
    text_count: int = 0


def parse_hex_color(value: str) -> RGB:
    """Parse ``#rgb`` or ``#rrggbb`` into an ``(r, g, b)`` tuple."""
    value = value.strip()
    if _HEX6_RE.match(value):
        return (int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16))
    if _HEX3_RE.match(value):
        return (int(value[1] * 2, 16), int(value[2] * 2, 16), int(value[3] * 2, 16))
    raise ValueError(f"Unsupported colour value: {value!r}")


def _fmt(value: float, decimals: int = 3) -> str:
    text = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


def svg_path_to_pdf(d: str) -> str:
    """Translate an SVG path ``d`` attribute into PDF path-construction operators.

    Supports ``M/L/H/V/C/S/Q/T/Z`` in both absolute and relative form. Arcs
    (``A``/``a``) are not produced by VTracer and are rejected explicitly
    rather than being silently mis-rendered.
    """
    tokens = _TOKEN_RE.findall(d)
    if not tokens:
        return ""

    out: list[str] = []
    index = 0
    command: str | None = None
    cx = cy = 0.0
    sx = sy = 0.0
    prev_op: str | None = None
    last_control: tuple[float, float] | None = None

    def number() -> float:
        nonlocal index
        if index >= len(tokens):
            raise ValueError("Truncated SVG path data")
        token = tokens[index]
        if token.isalpha():
            raise ValueError(f"Expected a number in SVG path, got {token!r}")
        index += 1
        return float(token)

    def pair() -> tuple[float, float]:
        return number(), number()

    while index < len(tokens):
        token = tokens[index]
        if token.isalpha():
            command = token
            index += 1
        if command is None:
            raise ValueError("SVG path data is missing a command")

        op = command.upper()
        relative = command.islower()

        if op == "Z":
            out.append("h")
            cx, cy = sx, sy
            prev_op = "Z"
            command = None
            last_control = None
            continue

        if op == "A":
            raise ValueError("SVG arc commands (A/a) are not supported")

        if op == "M":
            x, y = pair()
            if relative:
                x += cx
                y += cy
            cx, cy = x, y
            sx, sy = x, y
            out.append(f"{_fmt(x)} {_fmt(y)} m")
            prev_op = "M"
            last_control = None
            # Subsequent coordinate pairs after M are implicit L commands.
            command = "l" if relative else "L"

        elif op == "L":
            x, y = pair()
            if relative:
                x += cx
                y += cy
            cx, cy = x, y
            out.append(f"{_fmt(x)} {_fmt(y)} l")
            prev_op = "L"
            last_control = None

        elif op == "H":
            x = number()
            if relative:
                x += cx
            cx = x
            out.append(f"{_fmt(x)} {_fmt(cy)} l")
            prev_op = "L"
            last_control = None

        elif op == "V":
            y = number()
            if relative:
                y += cy
            cy = y
            out.append(f"{_fmt(cx)} {_fmt(y)} l")
            prev_op = "L"
            last_control = None

        elif op == "C":
            x1, y1, x2, y2, x, y = (number() for _ in range(6))
            if relative:
                x1 += cx
                y1 += cy
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            out.append(
                f"{_fmt(x1)} {_fmt(y1)} {_fmt(x2)} {_fmt(y2)} {_fmt(x)} {_fmt(y)} c"
            )
            last_control = (x2, y2)
            cx, cy = x, y
            prev_op = "C"

        elif op == "S":
            x2, y2, x, y = (number() for _ in range(4))
            if relative:
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            if prev_op in ("C", "S") and last_control is not None:
                x1 = 2 * cx - last_control[0]
                y1 = 2 * cy - last_control[1]
            else:
                x1, y1 = cx, cy
            out.append(
                f"{_fmt(x1)} {_fmt(y1)} {_fmt(x2)} {_fmt(y2)} {_fmt(x)} {_fmt(y)} c"
            )
            last_control = (x2, y2)
            cx, cy = x, y
            prev_op = "S"

        elif op == "Q":
            qx, qy, x, y = (number() for _ in range(4))
            if relative:
                qx += cx
                qy += cy
                x += cx
                y += cy
            x1 = cx + 2.0 / 3.0 * (qx - cx)
            y1 = cy + 2.0 / 3.0 * (qy - cy)
            x2 = x + 2.0 / 3.0 * (qx - x)
            y2 = y + 2.0 / 3.0 * (qy - y)
            out.append(
                f"{_fmt(x1)} {_fmt(y1)} {_fmt(x2)} {_fmt(y2)} {_fmt(x)} {_fmt(y)} c"
            )
            last_control = (qx, qy)
            cx, cy = x, y
            prev_op = "Q"

        elif op == "T":
            x, y = pair()
            if relative:
                x += cx
                y += cy
            if prev_op in ("Q", "T") and last_control is not None:
                qx = 2 * cx - last_control[0]
                qy = 2 * cy - last_control[1]
            else:
                qx, qy = cx, cy
            x1 = cx + 2.0 / 3.0 * (qx - cx)
            y1 = cy + 2.0 / 3.0 * (qy - cy)
            x2 = x + 2.0 / 3.0 * (qx - x)
            y2 = y + 2.0 / 3.0 * (qy - y)
            out.append(
                f"{_fmt(x1)} {_fmt(y1)} {_fmt(x2)} {_fmt(y2)} {_fmt(x)} {_fmt(y)} c"
            )
            last_control = (qx, qy)
            cx, cy = x, y
            prev_op = "T"

        else:  # pragma: no cover - guarded by the token regex
            raise ValueError(f"Unsupported SVG path command: {command!r}")

    return "\n".join(out)


def _pdf_text(value: str) -> str:
    """Encode a metadata string as a PDF hex string (UTF-16BE with BOM)."""
    return "<FEFF" + str(value).encode("utf-16-be").hex().upper() + ">"


def _rgba_operator(color: RGB) -> str:
    r, g, b = color
    return f"{r / 255.0:.5f} {g / 255.0:.5f} {b / 255.0:.5f} rg"


def _rgb_stroke_operator(color: RGB) -> str:
    r, g, b = color
    return f"{r / 255.0:.5f} {g / 255.0:.5f} {b / 255.0:.5f} RG"


# Standard Helvetica / Helvetica-Bold advance widths (1/1000 em) for ASCII 32-126.
_HELVETICA_ASCII = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
)
_HELVETICA_BOLD_ASCII = (
    278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
    975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
    333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
    611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584,
)

# PDF resource name, BaseFont and width table for each supported style.
_FONT_SPECS: dict[str, tuple[str, str, bool]] = {
    "regular": ("F1", "Helvetica", False),
    "bold": ("F2", "Helvetica-Bold", True),
    "italic": ("F3", "Helvetica-Oblique", False),
    "bolditalic": ("F4", "Helvetica-BoldOblique", True),
}


def _width_for_code(code: int, bold: bool) -> int:
    if 32 <= code <= 126:
        table = _HELVETICA_BOLD_ASCII if bold else _HELVETICA_ASCII
        return table[code - 32]
    return 611 if bold else 556


def text_width_em(text_bytes: bytes, font: str = "regular") -> float:
    """Return the advance width of WinAnsi *text_bytes* in em units."""
    spec = _FONT_SPECS.get(font, _FONT_SPECS["regular"])
    bold = spec[2]
    return sum(_width_for_code(code, bold) for code in text_bytes) / 1000.0


def _pdf_literal(data: bytes) -> str:
    """Encode bytes as an ASCII PDF literal string using octal escapes."""
    out: list[str] = []
    for code in data:
        if code in (0x28, 0x29, 0x5C):  # ( ) backslash
            out.append("\\" + chr(code))
        elif 32 <= code <= 126:
            out.append(chr(code))
        else:
            out.append(f"\\{code:03o}")
    return "(" + "".join(out) + ")"


def _text_operators(labels: Sequence[TextLabel], dpi: float, page_h: float) -> list[str]:
    """Build PDF text objects (in points, fill+stroke) for editable labels."""
    lines: list[str] = []
    pt_per_px = 72.0 / dpi
    for label in labels:
        try:
            encoded = label.text.encode("cp1252")
        except UnicodeEncodeError:
            # Should have been filtered out by labels.collect_text_labels(); never
            # drop a label silently if build_pdf() is called directly.
            continue
        if not encoded or "\n" in label.text or "\r" in label.text or "\t" in label.text:
            continue
        font_key = label.font if label.font in _FONT_SPECS else "regular"
        font_res = _FONT_SPECS[font_key][0]
        font_size = max(0.01, float(label.font_size) * pt_per_px)
        width_pt = text_width_em(encoded, font_key) * font_size
        tx = float(label.x) * pt_per_px - width_pt / 2.0
        baseline_y = page_h - float(label.y) * pt_per_px - 0.5 * 0.718 * font_size
        lines.append("q")
        lines.append(_rgba_operator(label.fill))
        if label.outline is not None:
            lines.append(_rgb_stroke_operator(label.outline))
            stroke_w = max(0.05, float(label.line_width) * pt_per_px)
            lines.append(f"{_fmt(stroke_w, 3)} w")
            lines.append("2 Tr")
        else:
            lines.append("0 Tr")
        lines.append("BT")
        lines.append(f"/{font_res} {_fmt(font_size, 3)} Tf")
        lines.append(f"1 0 0 1 {_fmt(tx, 3)} {_fmt(baseline_y, 3)} Tm")
        lines.append(f"{_pdf_literal(encoded)} Tj")
        lines.append("ET")
        lines.append("Q")
    return lines


def _opacity_key(opacity: float) -> int:
    """Quantise an opacity in [0, 1] to an integer alpha 0-255."""
    try:
        value = float(opacity)
    except (TypeError, ValueError):
        value = 1.0
    return max(0, min(255, int(round(value * 255.0))))


def _build_content(
    paths: Iterable[VectorPath],
    scale: float,
    page_h: float,
    text_labels: Sequence[TextLabel] = (),
    dpi: float = 72.0,
    page_w: float | None = None,
    background_color: RGB | None = None,
    gs_names: Mapping[int, str] | None = None,
) -> bytes:
    lines: list[str] = []
    if background_color is not None and page_w is not None:
        # Opaque page background for alpha-preserving exports: drawn first so
        # translucent vector paths on top compose over it exactly like PyMOL.
        lines.append(_rgba_operator(background_color))
        lines.append(f"0 0 {page_w:.4f} {page_h:.4f} re")
        lines.append("f")
    lines.extend(["q", f"{scale:.6f} 0 0 {-scale:.6f} 0 {page_h:.4f} cm"])
    last_color: RGB | None = None
    last_gs: str | None = None
    for path in paths:
        pdf_path = svg_path_to_pdf(path.d)
        if not pdf_path:
            continue
        if gs_names is not None:
            gs_name = gs_names.get(_opacity_key(path.opacity))
            if gs_name is not None and gs_name != last_gs:
                lines.append(f"/{gs_name} gs")
                last_gs = gs_name
        if path.fill != last_color:
            lines.append(_rgba_operator(path.fill))
            last_color = path.fill
        lines.append(pdf_path)
        lines.append("f*" if path.even_odd else "f")
    lines.append("Q")
    if text_labels:
        lines.extend(_text_operators(text_labels, dpi=dpi, page_h=page_h))
    return ("\n".join(lines) + "\n").encode("ascii")


def _extgstate_dictionary(opacity_key: int) -> bytes:
    alpha = opacity_key / 255.0
    return (
        "<< /Type /ExtGState "
        f"/ca {alpha:.5f} /CA {alpha:.5f} "
        "/BM /Normal >>"
    ).encode("ascii")


def _font_dictionary(resource_name: str, base_font: str, bold: bool) -> bytes:
    widths = " ".join(str(_width_for_code(code, bold)) for code in range(32, 256))
    return (
        "<< /Type /Font /Subtype /Type1 "
        f"/Name /{resource_name} /BaseFont /{base_font} "
        "/Encoding /WinAnsiEncoding "
        f"/FirstChar 32 /LastChar 255 /Widths [ {widths} ] >>"
    ).encode("ascii")


def build_pdf(
    paths: Sequence[VectorPath],
    *,
    width_px: int,
    height_px: int,
    dpi: float,
    title: str = "PyMOL vector export",
    creator: str = "PyMOL",
    producer: str | None = None,
    supersample: int = 1,
    text_labels: Sequence[TextLabel] = (),
    background_color: RGB | None = None,
) -> PdfBuildResult:
    """Build a single-page PDF from vector paths and optional editable text.

    ``width_px``/``height_px``/``dpi`` define the logical page size. When
    ``supersample`` > 1, path coordinates are expected in the supersampled
    raster space (``width_px * supersample`` pixels wide) and are scaled down
    so the page keeps the logical physical size while retaining finer curves.
    ``text_labels`` are written as real PDF text objects using WinAnsi-encoded
    standard Helvetica fonts; their coordinates are always in the logical
    ``width_px``/``height_px`` pixel space. Paths with ``opacity < 1`` are
    drawn with PDF ``/ExtGState`` ``/ca`` transparency; ``background_color``
    (RGB 0-255) paints an opaque full-page rectangle behind them. The PDF still
    contains no images or XObjects.
    """
    if width_px <= 0 or height_px <= 0:
        raise ValueError("width_px and height_px must be positive")
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    if isinstance(supersample, bool) or not isinstance(supersample, int) or not 1 <= supersample <= 3:
        raise ValueError(f"supersample must be 1, 2 or 3, got {supersample!r}")
    if producer is None:
        producer = f"PyMOL Vector PDF Exporter {__version__}"

    page_w = width_px / dpi * 72.0
    page_h = height_px / dpi * 72.0
    scale = 72.0 / dpi / supersample

    # Only embed standard fonts actually referenced by text labels.
    used_fonts: list[tuple[str, str, bool]] = []
    for label in text_labels:
        key = label.font if label.font in _FONT_SPECS else "regular"
        spec = _FONT_SPECS[key]
        if spec not in used_fonts:
            used_fonts.append(spec)
    effective_labels: list[TextLabel] = []
    for label in text_labels:
        try:
            label.text.encode("cp1252")
        except UnicodeEncodeError:
            continue
        if not label.text or any(ch in label.text for ch in "\n\r\t"):
            continue
        effective_labels.append(label)
    if not effective_labels:
        used_fonts = []

    # Transparency: only add ExtGState objects when at least one painted path
    # has opacity below 1. Opaque-only PDFs keep their exact previous structure.
    opacity_keys = {_opacity_key(path.opacity) for path in paths if path.d.strip()}
    has_transparency = any(key < 255 for key in opacity_keys)
    gs_entries: list[tuple[int, str]] = []
    gs_names: dict[int, str] | None = None
    if has_transparency:
        gs_names = {}
        for index, key in enumerate(sorted(opacity_keys)):
            name = f"GS{index + 1}"
            gs_names[key] = name
            gs_entries.append((key, name))

    raw_content = _build_content(
        paths,
        scale,
        page_h,
        text_labels=effective_labels,
        dpi=dpi,
        page_w=page_w,
        background_color=background_color,
        gs_names=gs_names,
    )
    compressed = zlib.compress(raw_content, 9)

    info = (
        "<< "
        f"/Title {_pdf_text(title)} "
        f"/Creator {_pdf_text(creator)} "
        f"/Producer {_pdf_text(producer)} "
        f"/Subject {_pdf_text('Vector PDF exported from PyMOL')} "
        f"/Keywords {_pdf_text('PyMOL, molecular graphics, vector PDF')} "
        ">>"
    ).encode("ascii")

    # Object numbering: 1-5 are fixed; font dictionaries come first (starting
    # at 6) and ExtGState dictionaries follow the fonts.
    font_object_numbers = {spec[0]: 6 + i for i, spec in enumerate(used_fonts)}
    first_gs_object = 6 + len(used_fonts)
    gs_object_numbers = {
        name: first_gs_object + i for i, (_key, name) in enumerate(gs_entries)
    }
    resource_parts: list[str] = ["/ProcSet [/PDF /Text]" if used_fonts else "/ProcSet [/PDF]"]
    if used_fonts:
        resource_parts.append(
            "/Font << "
            + " ".join(
                f"/{resource_name} {object_number} 0 R"
                for resource_name, object_number in font_object_numbers.items()
            )
            + " >>"
        )
    if gs_entries:
        resource_parts.append(
            "/ExtGState << "
            + " ".join(
                f"/{name} {gs_object_numbers[name]} 0 R" for _key, name in gs_entries
            )
            + " >>"
        )
    page = (
        "<< /Type /Page /Parent 2 0 R "
        f"/MediaBox [0 0 {page_w:.4f} {page_h:.4f}] "
        f"/Resources << {' '.join(resource_parts)} >> "
        "/Contents 4 0 R >>"
    ).encode("ascii")

    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        page,
        b"<< /Length "
        + str(len(compressed)).encode("ascii")
        + b" /Filter /FlateDecode >>\nstream\n"
        + compressed
        + b"\nendstream",
        info,
    ]
    for resource_name, base_font, bold in used_fonts:
        objects.append(_font_dictionary(resource_name, base_font, bold))
    for key, _name in gs_entries:
        objects.append(_extgstate_dictionary(key))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n"

    xref_offset = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 5 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")

    return PdfBuildResult(
        data=bytes(out),
        path_count=sum(1 for path in paths if path.d.strip()),
        page_width_pt=page_w,
        page_height_pt=page_h,
        text_count=len(effective_labels),
    )
