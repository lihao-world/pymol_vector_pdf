# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pymol_vector_pdf

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_plugin.py"


def _pyproject_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'(?ms)^\[project\].*?^version\s*=\s*"([^"]+)"', text)
    assert match, "version missing from pyproject.toml"
    return match.group(1)


def test_versions_are_consistent():
    init_text = (ROOT / "src" / "pymol_vector_pdf" / "__init__.py").read_text(encoding="utf-8")
    header = "\n".join(line for line in init_text.splitlines()[:10] if line.startswith("#"))
    assert f"# Version: {pymol_vector_pdf.__version__}" in header
    assert _pyproject_version() == pymol_vector_pdf.__version__


def test_build_plugin_zip_structure(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--out", str(tmp_path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    zip_path = tmp_path / f"pymol_vector_pdf-{pymol_vector_pdf.__version__}.zip"
    assert zip_path.is_file()
    assert (tmp_path / "SHA256SUMS.txt").is_file()
    assert zip_path.name in (tmp_path / "SHA256SUMS.txt").read_text(encoding="utf-8")

    with zipfile.ZipFile(zip_path) as archive:
        names = sorted(archive.namelist())
        assert "pymol_vector_pdf/__init__.py" in names
        assert all(name.startswith("pymol_vector_pdf/") for name in names)
        assert all(not name.endswith("/") for name in names)
        assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)
        init_text = archive.read("pymol_vector_pdf/__init__.py").decode("utf-8")
        assert init_text.startswith("# Name: Vector PDF Exporter")
        for required in (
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
            "_vendor/vtracer/vtracer.pyd",
            "_vendor/vtracer/LICENSE.txt",
        ):
            assert f"pymol_vector_pdf/{required}" in names, required
        assert "pymol_vector_pdf/_vendor/vtracer/vtracer.pyd" in names

    # PyMOL's Plugin Manager extracts archives with extract_zipfile() and
    # expects exactly one top-level package containing __init__.py.
    top_level = {name.split("/", 1)[0] for name in names}
    assert top_level == {"pymol_vector_pdf"}
    assert names.count("pymol_vector_pdf/__init__.py") == 1
    assert all(name.startswith("pymol_vector_pdf/") for name in names)


def test_default_output_path_is_pdf_on_desktop(tmp_path, monkeypatch):
    from pymol_vector_pdf import gui

    monkeypatch.setattr(gui, "desktop_directory", lambda: tmp_path)
    result = Path(gui.default_output_path())
    assert result.is_absolute()
    assert result.parent == tmp_path
    assert result.name == "pymol_vector.pdf"
    assert result.suffix == ".pdf"


def test_default_output_path_uses_real_desktop_folder():
    from pymol_vector_pdf import gui

    desktop = gui.desktop_directory()
    assert desktop.is_dir()
    assert gui.default_output_path() == str(desktop / "pymol_vector.pdf")
