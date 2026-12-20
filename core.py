# -*- coding: utf-8 -*-
"""High-level export pipeline for the PyMOL Vector PDF Exporter."""

from __future__ import annotations

import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .pdf import PdfBuildResult, build_pdf, parse_hex_color
from .tracer import (
    DETAIL_PRESETS,
    normalize_detail,
    trace_png_to_paths,
)

MIN_PIXELS = 64
MAX_PIXELS = 12000
MIN_DPI = 36.0
MAX_DPI = 2400.0
DEFAULT_WIDTH = 2400
DEFAULT_HEIGHT = 1800
DEFAULT_DPI = 300.0
DEFAULT_DETAIL = "fine"
DEFAULT_BACKGROUND = "auto"
DEFAULT_RAY = False
DEFAULT_SUPERSAMPLE = 1
DEFAULT_EDITABLE_TEXT = True
MAX_SUPERSAMPLE = 3
WORKER_TIMEOUT_SECONDS = 900
WORKER_ERROR_PREFIX = "PYMOL_VECTOR_PDF_ERROR "
WORKER_RESULT_PREFIX = "PYMOL_VECTOR_PDF_RESULT "

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_HEX6_BARE_RE = re.compile(r"^[0-9a-fA-F]{6}$")
_HEX0X_RE = re.compile(r"^0x[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class BackgroundSpec:
    """Normalized background request."""

    kind: str  # "current", "opaque" or "transparent"
    color: str | None  # PyMOL hex colour such as "0xffffff" for opaque requests
    label: str

    @property
    def transparent(self) -> bool:
        return self.kind == "transparent"


@dataclass(frozen=True)
class ExportResult:
    """Metadata returned by :func:`export_vector_pdf` and ``cmd.vector_pdf``."""

    output: str
    width: int
    height: int
    dpi: float
    detail: str
    background: str
    ray: bool
    transparent: bool
    path_count: int
    pdf_bytes: int
    png_bytes: int
    elapsed_seconds: float
    page_width_pt: float
    page_height_pt: float
    supersample: int = 1
    text_count: int = 0
    editable_text: bool = DEFAULT_EDITABLE_TEXT
    transparency: bool = False
    intermediate_png: str | None = None
    intermediate_svg: str | None = None
    warning: str | None = None

    @property
    def width_inches(self) -> float:
        return self.width / self.dpi

    @property
    def height_inches(self) -> float:
        return self.height / self.dpi

    @property
    def width_cm(self) -> float:
        return self.width_inches * 2.54

    @property
    def height_cm(self) -> float:
        return self.height_inches * 2.54

    @property
    def dpi_label(self) -> str:
        return f"{self.dpi:g}"

    def summary(self) -> str:
        """Human-readable one-block summary used by the command and GUI."""
        text = (
            f"Vector PDF written: {self.output}\n"
            f"  Page: {self.width} x {self.height} px @ {self.dpi_label} DPI "
            f"= {self.page_width_pt:.2f} x {self.page_height_pt:.2f} pt "
            f"({self.width_inches:.2f} x {self.height_inches:.2f} in, "
            f"{self.width_cm:.2f} x {self.height_cm:.2f} cm)\n"
            f"  Vector paths: {self.path_count} | embedded raster images: 0 | "
            f"PDF size: {self.pdf_bytes / 1024.0:.1f} KiB\n"
            f"  Mode: detail={self.detail}, ray={int(self.ray)}, "
            f"supersample={self.supersample}x, background={self.background} | "
            f"{self.elapsed_seconds:.2f} s"
        )
        if self.text_count:
            text += (
                f"\n  Editable text labels: {self.text_count} "
                "(real PDF text objects, editable in Illustrator)"
            )
        if self.transparency:
            text += (
                "\n  Transparency: preserved as semi-transparent PDF vector paths "
                "(alpha layers)"
            )
        if self.warning:
            text += f"\n  Warning: {self.warning}"
        if self.intermediate_png or self.intermediate_svg:
            text += "\n  Intermediates:"
            if self.intermediate_png:
                text += f" {self.intermediate_png}"
            if self.intermediate_svg:
                text += f" {self.intermediate_svg}"
        return text


@dataclass(frozen=True)
class PngVectorizeResult:
    """Result of converting an existing PNG file into a vector PDF."""

    output: str
    svg_output: str
    path_count: int
    pdf_bytes: int
    page_width_pt: float
    page_height_pt: float
    width_px: int
    height_px: int
    dpi: float
    detail: str
    supersample: int = 1
    text_count: int = 0
    label_fallback: str | None = None
    transparency: bool = False


def parse_bool(value: Any, name: str = "value") -> bool:
    """Parse Python/PyMOL-style boolean values."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        key = value.strip().lower()
        if key in ("1", "true", "yes", "on"):
            return True
        if key in ("0", "false", "no", "off"):
            return False
    raise ValueError(f"{name} must be true/false or 1/0, got {value!r}")


def validate_dimensions(width: Any, height: Any) -> tuple[int, int]:
    """Validate pixel dimensions and return ``(width, height)`` as integers."""

    def coerce(value: Any, name: str) -> int:
        if isinstance(value, bool):
            raise ValueError(f"{name} must be an integer pixel value, got {value!r}")
        try:
            if isinstance(value, float) and not value.is_integer():
                raise ValueError
            result = int(str(value).strip()) if isinstance(value, str) else int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer pixel value, got {value!r}") from None
        if result < MIN_PIXELS or result > MAX_PIXELS:
            raise ValueError(
                f"{name} must be between {MIN_PIXELS} and {MAX_PIXELS} pixels, got {result}"
            )
        return result

    return coerce(width, "width"), coerce(height, "height")


_DEFAULT_VIEWPORT = (640, 480)


def viewport_size(cmd: Any = None) -> tuple[int, int]:
    """Return the current PyMOL viewport size in pixels, or a 4:3 fallback."""
    if cmd is None:
        try:
            cmd = _pymol_cmd()
        except Exception:
            return _DEFAULT_VIEWPORT
    try:
        vw, vh = cmd.get_viewport()
        vw, vh = int(vw), int(vh)
        if vw > 0 and vh > 0:
            return vw, vh
    except Exception:
        pass
    return _DEFAULT_VIEWPORT


def recommended_height(width: Any, viewport: tuple[int, int] | None = None) -> int:
    """Return the height matching *viewport*'s aspect ratio for *width*.

    PyMOL's projection keeps the vertical field of view and changes the visible
    horizontal extent with the aspect ratio. Exporting at the window's aspect
    ratio therefore reproduces the framing seen in the PyMOL window instead of
    cropping/stretching it to a fixed 4:3 frame.
    """
    try:
        width_int = int(width)
    except (TypeError, ValueError):
        width_int = DEFAULT_WIDTH
    vw, vh = viewport if viewport is not None else _DEFAULT_VIEWPORT
    if vw <= 0 or vh <= 0:
        vw, vh = _DEFAULT_VIEWPORT
    height = int(round(width_int * float(vh) / float(vw)))
    return max(MIN_PIXELS, min(MAX_PIXELS, height))


def _is_auto_height(height: Any) -> bool:
    if height is None:
        return True
    if isinstance(height, str):
        return height.strip() in ("", "0")
    if isinstance(height, bool):
        return False
    return isinstance(height, (int, float)) and height == 0


def validate_dpi(dpi: Any) -> float:
    """Validate the physical resolution used for the PDF page size."""
    if isinstance(dpi, bool):
        raise ValueError(f"dpi must be a number, got {dpi!r}")
    try:
        result = float(str(dpi).strip()) if isinstance(dpi, str) else float(dpi)
    except (TypeError, ValueError):
        raise ValueError(f"dpi must be a number, got {dpi!r}") from None
    if not math.isfinite(result):
        raise ValueError("dpi must be a finite number")
    if result < MIN_DPI or result > MAX_DPI:
        raise ValueError(f"dpi must be between {MIN_DPI:g} and {MAX_DPI:g}, got {result:g}")
    return result


def validate_supersample(value: Any) -> int:
    """Validate the supersampling factor (1, 2 or 3)."""
    if isinstance(value, bool):
        raise ValueError(f"supersample must be 1, 2 or 3, got {value!r}")
    if isinstance(value, str):
        text = value.strip().lower().rstrip("x×").strip()
        try:
            result = int(text)
        except ValueError:
            raise ValueError(f"supersample must be 1, 2 or 3, got {value!r}") from None
    else:
        try:
            if isinstance(value, float) and not value.is_integer():
                raise ValueError
            result = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"supersample must be 1, 2 or 3, got {value!r}") from None
    if result < 1 or result > MAX_SUPERSAMPLE:
        raise ValueError(
            f"supersample must be between 1 and {MAX_SUPERSAMPLE}, got {result}"
        )
    return result


def resolve_output_path(filename: Any) -> Path:
    """Resolve, validate and normalize the requested PDF output path."""
    if filename is None:
        raise ValueError("A PDF output filename is required")
    text = str(filename).strip().strip('"').strip("'")
    if not text:
        raise ValueError("A PDF output filename is required")
    expanded = os.path.expandvars(os.path.expanduser(text))
    path = Path(os.path.abspath(expanded))
    if path.exists() and path.is_dir():
        raise ValueError(f"Output path is a directory, expected a .pdf file: {path}")
    suffix = path.suffix.lower()
    if suffix == "":
        path = path.with_suffix(".pdf")
    elif suffix != ".pdf":
        raise ValueError(f"Output filename must end with .pdf, got: {path.name}")
    return path


def normalize_background(cmd: Any, background: Any) -> BackgroundSpec:
    """Normalize ``auto``/``transparent``/colour names/hex into a BackgroundSpec."""
    raw = DEFAULT_BACKGROUND if background is None else str(background).strip()
    low = raw.lower()
    if low in ("", "auto", "current"):
        return BackgroundSpec("current", None, "current PyMOL background")
    if low in ("transparent", "none"):
        return BackgroundSpec("transparent", None, "transparent")

    if raw.startswith("#"):
        rgb = parse_hex_color(raw)
    elif _HEX6_BARE_RE.match(raw):
        rgb = parse_hex_color("#" + raw)
    elif _HEX0X_RE.match(raw):
        rgb = parse_hex_color("#" + raw[2:])
    else:
        try:
            color_tuple = cmd.get_color_tuple(raw)
        except Exception as exc:
            raise ValueError(
                f"Unknown background {raw!r}; use auto, transparent, white, black, "
                "a PyMOL colour name, or #RRGGBB"
            ) from exc
        if color_tuple is None or len(color_tuple) != 3:
            raise ValueError(f"Unknown background colour: {raw!r}")
        rgb = tuple(max(0, min(255, int(round(float(c) * 255.0)))) for c in color_tuple)
        rgb = (rgb[0], rgb[1], rgb[2])

    color = "0x{:02x}{:02x}{:02x}".format(*rgb)
    return BackgroundSpec("opaque", color, f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}")


def png_dimensions(png_path: str | Path) -> tuple[int, int]:
    """Read PNG width and height from the IHDR chunk using only the stdlib."""
    with open(png_path, "rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or not header.startswith(_PNG_SIGNATURE):
        raise ValueError(f"Not a valid PNG file: {png_path}")
    width, height = struct.unpack(">II", header[16:24])
    if width <= 0 or height <= 0:
        raise ValueError(f"Invalid PNG dimensions in {png_path}")
    return int(width), int(height)


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _vectorize_png_via_worker(
    png_path: Path,
    out_path: Path,
    svg_path: Path,
    *,
    width_px: int,
    height_px: int,
    dpi: float,
    detail: str,
    title: str,
    supersample: int,
    session_path: Path | None = None,
    render_width: int | None = None,
    render_height: int | None = None,
    ray: bool = False,
    bg_mode: str = "current",
    bg_color: str | None = None,
    editable_text: bool = False,
) -> PngVectorizeResult:
    """Run rendering (optional), tracing and PDF writing in a child process.

    PyMOL-related exports always render in this headless child from a saved
    ``.pse`` session, so neither native OpenGL readback nor native tracer
    faults can terminate the interactive PyMOL process. With
    ``editable_text=True`` the worker also converts visible PyMOL labels into
    real PDF text objects (or leaves them for outline tracing on fallback).
    """
    require_complete_installation()
    worker = plugin_package_dir() / "worker.py"
    request = {
        "png": str(png_path),
        "pdf": str(out_path),
        "svg": str(svg_path),
        "width": width_px,
        "height": height_px,
        "dpi": dpi,
        "detail": detail,
        "title": title,
        "supersample": supersample,
    }
    if session_path is not None:
        request.update(
            {
                "session": str(session_path),
                "render_width": render_width if render_width is not None else width_px * supersample,
                "render_height": render_height if render_height is not None else height_px * supersample,
                "ray": 1 if ray else 0,
                "bg_mode": bg_mode,
                "bg_color": bg_color,
                "editable_text": bool(editable_text),
            }
        )
    request_path = svg_path.with_name(f".{out_path.stem}.{os.getpid()}.trace_request.json")
    request_path.write_text(json.dumps(request), encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        try:
            proc = subprocess.run(
                [sys.executable, str(worker), str(request_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=WORKER_TIMEOUT_SECONDS,
                env=env,
                creationflags=creationflags,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Vector tracing timed out after {WORKER_TIMEOUT_SECONDS} seconds. "
                "Try detail='balanced', supersample=1, or a smaller width/height."
            ) from exc
    finally:
        if request_path.exists():
            try:
                request_path.unlink()
            except OSError:
                pass

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    if proc.returncode != 0:
        exit_code = proc.returncode & 0xFFFFFFFF
        worker_error = next(
            (
                line[len(WORKER_ERROR_PREFIX):].strip()
                for line in reversed(stdout.splitlines())
                if line.startswith(WORKER_ERROR_PREFIX)
            ),
            "",
        )
        stderr_tail = " | ".join(line.strip() for line in stderr.splitlines()[-4:] if line.strip())
        pieces = [
            f"Vector tracing subprocess failed (exit code 0x{exit_code:08X}).",
            "PyMOL is still running safely.",
            "Try detail='balanced' or supersample=1; if it persists, report this message.",
        ]
        if worker_error:
            pieces.append(f"Worker error: {worker_error}")
        if stderr_tail:
            pieces.append(f"Detail: {stderr_tail}")
        raise RuntimeError(" ".join(pieces))

    result_line = next(
        (line for line in reversed(stdout.splitlines()) if line.startswith(WORKER_RESULT_PREFIX)),
        None,
    )
    if result_line is None:
        raise RuntimeError(
            "Vector tracing subprocess returned no result. "
            f"Worker output: {stderr.strip()[-600:] or stdout.strip()[-600:] or '(empty)'}"
        )
    try:
        payload = json.loads(result_line[len(WORKER_RESULT_PREFIX):])
    except json.JSONDecodeError as exc:
        raise RuntimeError("Vector tracing subprocess returned malformed result data") from exc
    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise RuntimeError("Vector tracing subprocess finished without writing the PDF")
    return PngVectorizeResult(
        output=str(out_path),
        svg_output=str(svg_path),
        path_count=int(payload["path_count"]),
        pdf_bytes=int(payload["pdf_bytes"]),
        page_width_pt=float(payload["page_width_pt"]),
        page_height_pt=float(payload["page_height_pt"]),
        width_px=width_px,
        height_px=height_px,
        dpi=dpi,
        detail=detail,
        supersample=supersample,
        text_count=int(payload.get("text_count", 0)),
        label_fallback=payload.get("label_fallback"),
        transparency=bool(payload.get("transparency", False)),
    )


def vectorize_png_to_pdf(
    png_path: str | Path,
    pdf_path: str | Path,
    *,
    width_px: int | None = None,
    height_px: int | None = None,
    dpi: float = DEFAULT_DPI,
    detail: str = DEFAULT_DETAIL,
    title: str | None = None,
    svg_output: str | Path | None = None,
    supersample: int = 1,
    isolated: bool = False,
) -> PngVectorizeResult:
    """Convert an existing PNG image into a true vector PDF.

    ``width_px`` and ``height_px`` are the logical output dimensions. With
    ``supersample=2`` the PNG must be twice as large and path coordinates are
    scaled down onto the same logical page. ``isolated=True`` performs tracing
    in a child process (used by the PyMOL GUI for crash isolation). This
    function does not require PyMOL.
    """
    png_path = Path(png_path)
    if not png_path.is_file():
        raise FileNotFoundError(f"Input PNG not found: {png_path}")
    out_path = resolve_output_path(pdf_path)
    detail = normalize_detail(detail)
    dpi = validate_dpi(dpi)
    supersample = validate_supersample(supersample)
    actual_w, actual_h = png_dimensions(png_path)

    if width_px is None:
        if actual_w % supersample:
            raise ValueError(
                f"PNG width {actual_w} is not divisible by supersample={supersample}"
            )
        width_px = actual_w // supersample
    if height_px is None:
        if actual_h % supersample:
            raise ValueError(
                f"PNG height {actual_h} is not divisible by supersample={supersample}"
            )
        height_px = actual_h // supersample
    width_px, height_px = validate_dimensions(width_px, height_px)
    render_w = width_px * supersample
    render_h = height_px * supersample
    if render_w > MAX_PIXELS or render_h > MAX_PIXELS:
        raise ValueError(
            f"width x supersample and height x supersample must be <= {MAX_PIXELS} pixels; "
            f"got {render_w}x{render_h}. Lower width/height or supersample."
        )
    if (actual_w, actual_h) != (render_w, render_h):
        raise ValueError(
            f"PNG dimensions are {actual_w}x{actual_h}, expected {render_w}x{render_h} "
            f"(output {width_px}x{height_px}, supersample {supersample})"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if title is None:
        title = out_path.stem

    temp_ctx: tempfile.TemporaryDirectory[str] | None = None
    try:
        if svg_output is None:
            temp_ctx = tempfile.TemporaryDirectory(prefix="pymol_vector_pdf_svg_")
            svg_path = Path(temp_ctx.name) / "trace.svg"
        else:
            svg_path = Path(svg_output)
            svg_path.parent.mkdir(parents=True, exist_ok=True)

        if isolated:
            return _vectorize_png_via_worker(
                png_path,
                out_path,
                svg_path,
                width_px=width_px,
                height_px=height_px,
                dpi=dpi,
                detail=detail,
                title=title,
                supersample=supersample,
            )

        paths = trace_png_to_paths(png_path, svg_path, detail=detail)
        pdf_result: PdfBuildResult = build_pdf(
            paths,
            width_px=width_px,
            height_px=height_px,
            dpi=dpi,
            title=title,
            supersample=supersample,
        )
        _write_atomic(out_path, pdf_result.data)

        return PngVectorizeResult(
            output=str(out_path),
            svg_output=str(svg_path),
            path_count=pdf_result.path_count,
            pdf_bytes=len(pdf_result.data),
            page_width_pt=pdf_result.page_width_pt,
            page_height_pt=pdf_result.page_height_pt,
            width_px=width_px,
            height_px=height_px,
            dpi=dpi,
            detail=detail,
            supersample=supersample,
        )
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()


def _pymol_cmd():
    try:
        from pymol import cmd  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise RuntimeError(
            "PyMOL is required for export_vector_pdf(). Run this code inside PyMOL "
            "or install the 'pymol-open-source' package."
        ) from exc
    return cmd


# Files that must ship together for the isolated worker export to run. The
# bundled VTracer binary is only required on Windows (other platforms may use
# an externally installed ``vtracer`` package).
_RUNTIME_FILES = (
    "__init__.py",
    "core.py",
    "gui.py",
    "labels.py",
    "menu.py",
    "pdf.py",
    "quantize.py",
    "tracer.py",
    "worker.py",
    "_version.py",
    "_vendor/__init__.py",
    "_vendor/vtracer/__init__.py",
)


def plugin_package_dir() -> Path:
    """Return the directory that contains this plugin's modules.

    Resolve through the imported package's ``__path__`` first so the worker
    script is found regardless of the plugin folder name (GitHub archives
    install as ``<repository>-<branch>``) or unusual module loaders. Fall back
    to this file's directory only when no package metadata is available.
    """
    package_name = __package__ or ""
    if package_name:
        # __package__ is the plugin package itself, e.g. ``PyMOL-Vector-PDF-main``
        # or PyMOL's nested plugin module name ``pmg_tk.startup.<folder>``.
        module = sys.modules.get(package_name)
        search_paths = getattr(module, "__path__", None)
        if search_paths:
            candidates = [Path(entry) for entry in search_paths]
            for candidate in candidates:
                if (candidate / "worker.py").is_file():
                    return candidate
            return candidates[0]
    if "__file__" in globals():
        return Path(__file__).resolve().parent
    raise RuntimeError("Cannot determine the Vector PDF Exporter plugin directory")


def missing_runtime_files(package_dir: str | Path | None = None) -> list[str]:
    """Return plugin runtime files missing from an installation directory."""
    directory = Path(package_dir) if package_dir is not None else plugin_package_dir()
    required = list(_RUNTIME_FILES)
    if sys.platform == "win32":
        required.append("_vendor/vtracer/vtracer.pyd")
    return [relative for relative in required if not (directory / relative).is_file()]


def _installation_error(missing: list[str]) -> str:
    package_dir = plugin_package_dir()
    lines: list[str] = []
    if "worker.py" in missing:
        lines.append(f"Vector tracing worker is missing: {package_dir / 'worker.py'}")
    lines.extend(
        [
            "Vector PDF Exporter installation is incomplete.",
            f"Plugin folder: {package_dir}",
            f"Missing file(s): {', '.join(missing)}",
            "This usually happens when an older, partially copied or manually edited copy of "
            "the plugin (for example an old 'pymol_vector_pdf' folder) is still installed.",
            "To fix it: open PyMOL -> Plugin -> Plugin Manager, uninstall every existing "
            "Vector PDF Exporter / pymol_vector_pdf entry, restart PyMOL, then install the "
            "latest repository ZIP (Plugin Manager -> Install New Plugin -> Install from "
            "local file) and restart PyMOL again.",
        ]
    )
    return "\n".join(lines)


def require_complete_installation() -> None:
    """Raise an actionable error when files of this plugin are missing."""
    missing = missing_runtime_files()
    if missing:
        raise RuntimeError(_installation_error(missing))


def export_vector_pdf(
    filename: str | Path,
    *,
    width: int = DEFAULT_WIDTH,
    height: int | None = None,
    dpi: float = DEFAULT_DPI,
    detail: str = DEFAULT_DETAIL,
    background: str = DEFAULT_BACKGROUND,
    ray: bool = DEFAULT_RAY,
    supersample: int = DEFAULT_SUPERSAMPLE,
    editable_text: bool = DEFAULT_EDITABLE_TEXT,
    keep_work: bool = False,
    title: str | None = None,
) -> ExportResult:
    """Export the current PyMOL view as a single-page PDF of paths and text.

    A temporary ``.pse`` session is saved and handed to the child process,
    which renders the view, traces it with VTracer and writes the PDF. Native
    OpenGL readback faults and native tracer faults therefore cannot terminate
    PyMOL. The PDF page always uses the logical ``width``/``height``/``dpi``
    size; rendering uses ``width * supersample`` by ``height * supersample``
    pixels. When ``height`` is omitted (or 0), it is derived from the current
    PyMOL viewport aspect ratio for ``width`` so the export keeps the window's
    framing instead of being cropped to a fixed 4:3 frame.

    With ``editable_text=True`` (default), visible PyMOL labels are removed
    from the raster pass and written as real PDF text objects (standard
    Helvetica, WinAnsi characters), so text stays editable in Illustrator and
    other vector editors. Labels containing characters outside WinAnsi (for
    example CJK or Greek) are automatically kept as traced outlines and a
    warning is returned.
    """
    started = time.perf_counter()
    require_complete_installation()
    cmd = _pymol_cmd()

    if _is_auto_height(height):
        width_int, _ = validate_dimensions(width, width)
        height = recommended_height(width_int, viewport_size(cmd))
    width, height = validate_dimensions(width, height)
    supersample = validate_supersample(supersample)
    render_w = width * supersample
    render_h = height * supersample
    if render_w > MAX_PIXELS or render_h > MAX_PIXELS:
        raise ValueError(
            f"width x supersample and height x supersample must be <= {MAX_PIXELS} pixels; "
            f"got {render_w}x{render_h}. Lower width/height or supersample."
        )
    dpi = validate_dpi(dpi)
    detail = normalize_detail(detail)
    ray = parse_bool(ray, "ray")
    keep_work = parse_bool(keep_work, "keep_work")
    editable_text = parse_bool(editable_text, "editable_text")
    bg_spec = normalize_background(cmd, background)

    out_path = resolve_output_path(filename)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    orig_opaque = cmd.get("opaque_background")
    try:
        current_opaque = parse_bool(orig_opaque, "opaque_background")
    except ValueError:
        current_opaque = True
    transparent = bg_spec.transparent or (bg_spec.kind == "current" and not current_opaque)
    if bg_spec.kind == "opaque":
        background_label = bg_spec.label or "custom colour"
        bg_mode = "opaque"
        bg_color = bg_spec.color
    elif bg_spec.kind == "transparent":
        background_label = "transparent"
        bg_mode = "transparent"
        bg_color = None
    else:
        background_label = "transparent (current setting)" if transparent else "current"
        bg_mode = "current"
        bg_color = None

    temp_ctx = tempfile.TemporaryDirectory(prefix="pymol_vector_pdf_")
    try:
        work_dir = Path(temp_ctx.name)
        if keep_work:
            png_path = out_path.parent / f"{out_path.stem}_pymol.png"
            svg_path = out_path.parent / f"{out_path.stem}_traced.svg"
        else:
            png_path = work_dir / "render.png"
            svg_path = work_dir / "trace.svg"

        # Render, trace and write in a headless child process from a temporary
        # session. This is safe for every export path (headless, ray-traced or
        # GUI viewport) and keeps the user's live PyMOL scene/settings intact.
        session_path = work_dir / "session.pse"
        try:
            cmd.save(str(session_path), format="pse", quiet=1)
        except Exception as exc:
            raise RuntimeError(
                f"Could not save the current PyMOL session for export: {exc}"
            ) from exc
        if not session_path.is_file() or session_path.stat().st_size == 0:
            raise RuntimeError("PyMOL did not write the temporary session file for export")

        conversion = _vectorize_png_via_worker(
            png_path,
            out_path,
            svg_path,
            width_px=width,
            height_px=height,
            dpi=dpi,
            detail=detail,
            title=title or out_path.stem,
            supersample=supersample,
            session_path=session_path,
            render_width=render_w,
            render_height=render_h,
            ray=ray,
            bg_mode=bg_mode,
            bg_color=bg_color,
            editable_text=editable_text,
        )

        if not png_path.is_file() or png_path.stat().st_size == 0:
            raise RuntimeError(
                "PyMOL did not produce an image. Make sure at least one object is visible."
            )
        actual_png_size = png_dimensions(png_path)
        if actual_png_size != (render_w, render_h):
            raise RuntimeError(
                f"PyMOL produced a {actual_png_size[0]}x{actual_png_size[1]} image, "
                f"expected {render_w}x{render_h}"
            )
        png_bytes = png_path.stat().st_size

        warning = None
        if conversion.path_count == 0 and conversion.text_count == 0:
            warning = (
                "No visible pixels were traced; the PDF is valid but contains no "
                "drawing paths. Check the view and background contrast."
            )
        if conversion.label_fallback:
            warning = (
                f"{warning} {conversion.label_fallback}" if warning else conversion.label_fallback
            )

        return ExportResult(
            output=str(out_path),
            width=width,
            height=height,
            dpi=dpi,
            detail=detail,
            background=background_label,
            ray=ray,
            transparent=transparent,
            path_count=conversion.path_count,
            pdf_bytes=conversion.pdf_bytes,
            png_bytes=png_bytes,
            elapsed_seconds=time.perf_counter() - started,
            page_width_pt=conversion.page_width_pt,
            page_height_pt=conversion.page_height_pt,
            supersample=supersample,
            text_count=conversion.text_count,
            editable_text=editable_text,
            transparency=conversion.transparency,
            intermediate_png=str(png_path) if keep_work else None,
            intermediate_svg=str(svg_path) if keep_work else None,
            warning=warning,
        )
    finally:
        temp_ctx.cleanup()


def detail_choices() -> list[str]:
    """Return the supported detail preset names."""
    return list(DETAIL_PRESETS.keys())
