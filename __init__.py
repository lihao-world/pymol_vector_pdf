# Name: Vector PDF Exporter
# Version: 1.6.1
# Description: Export the current PyMOL view as a true vector PDF with no embedded raster images.
# Author: PyMOL Vector PDF contributors
# License: MIT

"""PyMOL Vector PDF Exporter.

Adds the PNG-style ``pdf`` command (with ``vector_pdf`` kept as a compatible
alias), a ``File -> Export Image As -> PDF...`` menu entry, and a graphical
dialog to PyMOL. The current view is rendered by PyMOL, converted to smooth
Bezier vector paths with VTracer, and written as a single-page PDF that
contains no raster images.
"""

from __future__ import annotations

from pathlib import Path

from ._version import __version__
from .core import (
    DEFAULT_BACKGROUND,
    DEFAULT_DETAIL,
    DEFAULT_DPI,
    DEFAULT_EDITABLE_TEXT,
    DEFAULT_RAY,
    DEFAULT_SUPERSAMPLE,
    DEFAULT_WIDTH,
    ExportResult,
    export_vector_pdf,
    missing_runtime_files,
    normalize_background,
    parse_bool,
    plugin_package_dir,
    png_dimensions,
    resolve_output_path,
    vectorize_png_to_pdf,
)
from .pdf import TextLabel, VectorPath, build_pdf, svg_path_to_pdf
from .tracer import DETAIL_NAMES, DETAIL_PRESETS

__all__ = [
    "__version__",
    "DETAIL_NAMES",
    "DETAIL_PRESETS",
    "DEFAULT_EDITABLE_TEXT",
    "ExportResult",
    "TextLabel",
    "VectorPath",
    "build_pdf",
    "export_vector_pdf",
    "normalize_background",
    "pdf",
    "png_dimensions",
    "resolve_output_path",
    "svg_path_to_pdf",
    "vector_pdf",
    "vectorize_png_to_pdf",
]

_PLUGIN_LABEL = "Vector PDF Exporter..."


def _run_export_command(
    command_name: str,
    filename: str = "",
    width: int = DEFAULT_WIDTH,
    height: int = 0,
    dpi: float = DEFAULT_DPI,
    detail: str = DEFAULT_DETAIL,
    background: str = DEFAULT_BACKGROUND,
    ray: int = DEFAULT_RAY,
    supersample: int = DEFAULT_SUPERSAMPLE,
    editable_text: int = DEFAULT_EDITABLE_TEXT,
    keep_work: int = 0,
    quiet: int = 0,
):
    """Shared implementation for the ``pdf`` and ``vector_pdf`` commands."""
    try:
        result: ExportResult = export_vector_pdf(
            filename,
            width=width,
            height=height,
            dpi=dpi,
            detail=detail,
            background=background,
            ray=ray,
            supersample=supersample,
            editable_text=editable_text,
            keep_work=keep_work,
        )
    except Exception as exc:
        try:
            from pymol import CmdException  # type: ignore
        except ImportError:
            raise exc
        raise CmdException(f"{command_name}: {exc}") from exc

    if not parse_bool(quiet, "quiet"):
        print(result.summary())
    return result.output


def pdf(
    filename: str = "",
    width: int = DEFAULT_WIDTH,
    height: int = 0,
    dpi: float = DEFAULT_DPI,
    ray: int = DEFAULT_RAY,
    detail: str = DEFAULT_DETAIL,
    background: str = DEFAULT_BACKGROUND,
    supersample: int = DEFAULT_SUPERSAMPLE,
    editable_text: int = DEFAULT_EDITABLE_TEXT,
    keep_work: int = 0,
    quiet: int = 0,
):
    """Export the current PyMOL view as a vector PDF (PNG-style command).

    DESCRIPTION
        Vector-PDF counterpart of PyMOL's ``png`` command. Renders the current
        viewport with PyMOL (viewport renderer by default, exactly like the
        interactive view), vectorizes the structure into high-fidelity Bezier
        paths, and writes a single-page PDF 1.4 file with no embedded raster
        images. All currently visible representations are included: cartoon,
        sticks, spheres, lines, surfaces, meshes, dots, labels and measurements.
        By default, visible labels are written as real editable PDF text objects
        instead of traced outlines (see editable_text below).

    USAGE
        pdf filename [, width [, height [, dpi [, ray]]]]
        pdf filename, width=2400, height=1800, dpi=300, ray=0,
            detail=fine, supersample=1, background=white

        The first five arguments follow the same order as ``png``:
        filename, width, height, dpi, ray.

    ARGUMENTS
        filename = str: output .pdf path; directories are created and a .pdf
                   extension is appended when omitted.
        width, height = int: logical output resolution in pixels (64-12000;
                        width x supersample must stay <= 12000).
                        Default width: 2400. When height is omitted or 0, it is
                        computed from the current PyMOL viewport aspect ratio
                        so the PDF keeps the window's framing (4:3 viewport ->
                        1800; 16:9 viewport -> 1350). Pass an explicit height
                        to force a fixed frame.
        dpi = float: resolution used to compute the physical page size
              (36-2400). Page size = pixels / dpi. Default: 300.
        ray = 0 or 1: 0 uses the viewport renderer (default, matches the PyMOL
              window); 1 uses PyMOL's ray tracer (different lighting/shadows).
        detail = compact | balanced | fine | ultra: tracing fidelity preset.
                 Default: fine. Use ultra for the smallest colour steps (largest
                 files), compact for small preview files.
        background = auto | transparent | white | black | a PyMOL colour name |
                     #RRGGBB. "auto" keeps the current PyMOL background and
                     opaque_background setting. Default: auto.
        supersample = 1 | 2 | 3: render/trace at N x resolution and scale the
                      paths onto the same logical page size. Default: 1 (fast).
                      Use 2 or 3 for extra fine-label/thin-stick fidelity (slower).
        editable_text = 1 or 0: 1 (default) writes visible PyMOL labels as real
                      PDF text objects (standard Helvetica, editable in Adobe
                      Illustrator). Labels containing characters outside the
                      Western European WinAnsi set (e.g. Chinese or Greek) are
                      automatically kept as traced outlines with a warning.
                      Set 0 to force outline tracing for every label.
        keep_work = 1 or 0: keep intermediate <name>_pymol.png and
                    <name>_traced.svg next to the PDF. Default: 0.
        quiet = 1 or 0: suppress the summary in the PyMOL log. Default: 0.

    RETURNS
        The absolute path of the written PDF file.

    EXAMPLES
        pdf figure.pdf
        pdf figure.pdf, 2400, 1800, 300, 0
        pdf figure.pdf, 3600, 2700, 600, 0, detail=ultra, supersample=2, background=white
        pdf figure.pdf, ray=1, detail=fine, background=white
        pdf figure.pdf, background=transparent, detail=fine
        pdf figure.pdf, editable_text=1      # labels as real, editable text
        pdf figure.pdf, editable_text=0      # force labels as vector outlines

    SEE ALSO
        png, vector_pdf, vector_pdf_gui, ray
    """
    return _run_export_command(
        "pdf",
        filename=filename,
        width=width,
        height=height,
        dpi=dpi,
        detail=detail,
        background=background,
        ray=ray,
        supersample=supersample,
        editable_text=editable_text,
        keep_work=keep_work,
        quiet=quiet,
    )


def vector_pdf(
    filename: str = "",
    width: int = DEFAULT_WIDTH,
    height: int = 0,
    dpi: float = DEFAULT_DPI,
    detail: str = DEFAULT_DETAIL,
    background: str = DEFAULT_BACKGROUND,
    ray: int = DEFAULT_RAY,
    supersample: int = DEFAULT_SUPERSAMPLE,
    editable_text: int = DEFAULT_EDITABLE_TEXT,
    keep_work: int = 0,
    quiet: int = 0,
):
    """Vector PDF export with explicit keyword ordering (compatible alias).

    ``vector_pdf`` is kept for compatibility with earlier releases. New scripts
    can use :func:`pdf`, whose positional arguments match PyMOL's ``png``
    command: ``pdf filename [, width [, height [, dpi [, ray]]]]``. Keyword
    arguments are identical for both commands (detail defaults to ``fine``,
    ray defaults to 0, supersample defaults to 1, editable_text defaults to 1).
    """
    return _run_export_command(
        "vector_pdf",
        filename=filename,
        width=width,
        height=height,
        dpi=dpi,
        detail=detail,
        background=background,
        ray=ray,
        supersample=supersample,
        editable_text=editable_text,
        keep_work=keep_work,
        quiet=quiet,
    )


def vector_pdf_gui():
    """Open the Vector PDF Exporter dialog (same action as the Plugin menu)."""
    from .gui import launch_dialog

    launch_dialog()


_PLUGIN_METADATA_MARKER = "# Name: Vector PDF Exporter"


def _version_key(version: str) -> tuple[int, ...]:
    match = None
    import re

    match = re.search(r"\d+(?:\.\d+)*", version or "")
    if not match:
        return ()
    return tuple(int(part) for part in match.group(0).split("."))


def _directory_plugin_version(entry: Path, header: str) -> str:
    import re

    try:
        version_text = (entry / "_version.py").read_text(encoding="utf-8", errors="replace")
    except OSError:
        version_text = ""
    match = re.search(r"""__version__\s*=\s*["']([^"']+)["']""", version_text)
    if match:
        return match.group(1)
    match = re.search(r"^#\s*Version:\s*(\S+)", header, re.MULTILINE)
    return match.group(1) if match else ""


def _find_conflicting_plugin_installations() -> list[str]:
    """Return other PyMOL startup plugins that are also this exporter.

    Users who upgraded from an older ZIP often still have the legacy
    ``pymol_vector_pdf`` folder in PyMOL's startup directory. PyMOL loads every
    plugin folder, so a stale copy could overwrite ``pdf``/menu callbacks with
    an old or incomplete implementation (for example one without ``worker.py``).
    A complete copy disables other copies for the current session (in memory
    only; user files and preferences are never modified). An incomplete copy
    never disables a complete or newer installation, so the healthy copy can
    take over; a newer complete copy is left to load and win.
    """
    try:
        if missing_runtime_files():
            return []
    except Exception:
        return []
    try:
        from pymol import plugins as pymol_plugins  # type: ignore
    except Exception:
        return []
    try:
        plugin_dir = plugin_package_dir()
        startup_paths = list(pymol_plugins.get_startup_path())
        own_version = __version__
    except Exception:
        return []

    conflicts: list[str] = []
    seen: set[str] = set()
    for base in startup_paths:
        try:
            base_path = Path(base)
            if not base_path.is_dir():
                continue
            entries = list(base_path.iterdir())
        except (OSError, TypeError, ValueError):
            continue
        for entry in entries:
            name = entry.name
            if name.startswith((".", "_")) or name in seen:
                continue
            try:
                if not entry.is_dir() or entry.resolve() == plugin_dir:
                    continue
                init_file = entry / "__init__.py"
                if not init_file.is_file():
                    continue
                with open(init_file, "r", encoding="utf-8", errors="replace") as handle:
                    header = handle.read(1500)
            except (OSError, ValueError):
                continue
            if _PLUGIN_METADATA_MARKER not in header:
                continue
            other_missing = missing_runtime_files(entry)
            if not other_missing:
                other_version = _directory_plugin_version(entry, header)
                if _version_key(other_version) > _version_key(own_version):
                    # Let a newer complete copy load later and take over.
                    continue
            seen.add(name)
            conflicts.append(name)
            # In-memory only: stop PyMOL from auto-loading this other copy
            # later in the current startup sequence. Do not save preferences.
            try:
                pymol_plugins.autoload[name] = False
            except Exception:
                pass
    return conflicts


def _warn_about_installation_problems(conflicts: list[str]) -> None:
    if conflicts:
        names = ", ".join(repr(name) for name in conflicts)
        print(
            f" Vector PDF Exporter: found another installed copy ({names}); "
            "it is disabled for this session. Uninstall the old Vector PDF Exporter "
            "entry in Plugin Manager so only one copy remains, then restart PyMOL."
        )
    try:
        missing = missing_runtime_files()
    except Exception:
        return
    if missing:
        print(
            " Vector PDF Exporter: installation is incomplete (missing "
            + ", ".join(missing)
            + "). Reinstall the latest plugin ZIP in Plugin Manager and remove old copies."
        )


def _register_commands() -> None:
    try:
        from pymol import cmd  # type: ignore
    except Exception:
        return  # allows importing pure helpers without PyMOL installed
    try:
        for name, function in (
            ("pdf", pdf),
            ("vector_pdf", vector_pdf),
            ("vector_pdf_gui", vector_pdf_gui),
        ):
            cmd.extend(name, function)
            # PyMOL's cmd.extend() only populates cmd.keyword (the command-line
            # parser) and does not expose the function as a module attribute.
            # Setting it as well enables ``cmd.vector_pdf(...)`` in scripts.
            setattr(cmd, name, function)
    except Exception as exc:  # pragma: no cover - depends on PyMOL internals
        print(f" Vector PDF Exporter: command registration failed: {exc}")


def __init_plugin__(app=None):
    """PyMOL plugin entry point: register menus.

    Adds ``File -> Export Image As -> PDF...`` to the main menu bar and keeps
    the dedicated entry under ``Plugin -> Vector PDF Exporter...``.
    """
    from .gui import launch_dialog
    from .menu import install_export_menu

    def open_dialog():
        launch_dialog()

    pmgapp = app
    plugins = None
    try:
        from pymol import plugins as pymol_plugins  # type: ignore

        plugins = pymol_plugins
    except Exception as exc:  # pragma: no cover - only outside PyMOL
        print(f" Vector PDF Exporter: menu registration skipped ({exc})")
        return

    if pmgapp is None:
        try:
            pmgapp = plugins.get_pmgapp()
        except Exception:
            pmgapp = None
    menu_bar = getattr(pmgapp, "menuBar", None) if pmgapp is not None else None

    # Modern Qt builds expose a dedicated PluginQt menu; the generic helper
    # adds a direct item there ("Plugin -> Vector PDF Exporter...").
    if getattr(plugins, "HAVE_QT", False) and menu_bar is not None:
        try:
            plugins.addmenuitemqt(_PLUGIN_LABEL, open_dialog)
        except Exception as exc:  # pragma: no cover - Qt unavailable at runtime
            print(f" Vector PDF Exporter: Qt menu registration failed ({exc})")
    elif menu_bar is not None:
        submenu = "VectorPDFExporter"
        try:
            menu_bar.addcascademenu(
                "Plugin",
                submenu,
                "Vector PDF Exporter",
                label="Vector PDF Exporter",
            )
        except Exception:
            pass  # submenu already exists when the plugin is reloaded
        try:
            menu_bar.addmenuitem(
                submenu,
                "command",
                "Export the current PyMOL view as a vector PDF",
                label="Export current view as Vector PDF...",
                command=open_dialog,
            )
        except Exception as exc:  # pragma: no cover - depends on Tk skin
            print(f" Vector PDF Exporter: Tk menu registration failed ({exc})")

    # Main integration requested by users: File -> Export Image As -> PDF...
    install_export_menu(pmgapp, menu_bar)


_CONFLICTING_INSTALLATIONS = _find_conflicting_plugin_installations()
_warn_about_installation_problems(_CONFLICTING_INSTALLATIONS)
_register_commands()
