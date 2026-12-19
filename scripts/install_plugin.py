# -*- coding: utf-8 -*-
"""Install the plugin package into PyMOL's startup directory.

Run this script with the same Python interpreter that runs PyMOL. It copies the
complete ``pymol_vector_pdf`` package (including the vendored VTracer runtime)
from ``src/`` into PyMOL's user startup directory, which is equivalent to
extracting the release ZIP into ``Lib/site-packages/pmg_tk/startup``.
"""

from __future__ import annotations

import argparse
import importlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pymol_vector_pdf"


def detect_startup_dir() -> Path:
    """Return the preferred writable PyMOL startup directory."""
    try:
        pymol = importlib.import_module("pymol")
        importlib.import_module("pymol.plugins")
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise SystemExit(
            "PyMOL is not importable from this Python interpreter. Run this script "
            "with the Python executable that runs PyMOL."
        ) from exc

    candidates: list[Path] = []
    try:
        from pmg_tk import startup as tk_startup  # type: ignore

        candidates.extend(Path(p) for p in tk_startup.__path__)
    except Exception:
        pass
    try:
        candidates.extend(Path(p) for p in pymol.plugins.get_startup_path(True))
    except Exception:
        pass

    # Prefer the Tk/Qt startup directory over PyMOL's built-in read-only data.
    for candidate in candidates:
        lowered = str(candidate).lower().replace("\\", "/")
        if ("pmg_tk" in lowered or "pmg_qt" in lowered) and candidate.is_dir():
            return candidate
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise SystemExit("Could not locate a PyMOL plugin startup directory.")


def install(target: Path) -> Path:
    if not (SRC / "__init__.py").is_file():
        raise SystemExit("Missing plugin source file: __init__.py")
    target.mkdir(parents=True, exist_ok=True)
    destination = target / "pymol_vector_pdf"
    shutil.copytree(
        SRC,
        destination,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        help="Explicit PyMOL startup directory (defaults to auto-detection)",
    )
    args = parser.parse_args(argv)

    target = Path(args.target).resolve() if args.target else detect_startup_dir()
    destination = install(target)
    print(f"Installed Vector PDF Exporter to: {destination}")
    print("Restart PyMOL, then use: File -> Export Image As -> PDF...")
    print("or run the command: pdf figure.pdf  (vector_pdf is a compatible alias)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
