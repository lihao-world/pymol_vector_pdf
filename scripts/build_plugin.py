# -*- coding: utf-8 -*-
"""Build the self-contained PyMOL plugin ZIP and (optionally) wheel/sdist.

The plugin ZIP is drop-in ready for Windows PyMOL installations: it contains
the ``pymol_vector_pdf`` package including the vendored VTracer runtime, so a
user only has to extract it into PyMOL's ``pmg_tk/startup`` directory.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pymol_vector_pdf"
INCLUDED_SUFFIXES = {".py", ".pyd", ".txt", ".pyi", ".typed"}


def read_version() -> str:
    text = (SRC / "_version.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    if not match:
        raise RuntimeError("Could not read __version__ from _version.py")
    return match.group(1)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_plugin_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(SRC.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix.lower() in {".pyc", ".pyo"}:
            continue
        if path.suffix.lower() not in INCLUDED_SUFFIXES:
            continue
        files.append(path)
    if SRC / "__init__.py" not in files:
        raise FileNotFoundError("Missing plugin source file: __init__.py")
    return files


def build_plugin_zip(version: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"pymol_vector_pdf-{version}.zip"
    files = collect_plugin_files()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source in files:
            arcname = "pymol_vector_pdf/" + source.relative_to(SRC).as_posix()
            archive.write(source, arcname)

    # Verify the structure expected by PyMOL's Plugin Manager and drop-in use:
    # <zip>/pymol_vector_pdf/__init__.py plus the vendored tracer.
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        if "pymol_vector_pdf/__init__.py" not in names:
            raise RuntimeError("Built ZIP is missing pymol_vector_pdf/__init__.py")
        if any(not name.startswith("pymol_vector_pdf/") for name in names):
            raise RuntimeError("Built ZIP contains entries outside pymol_vector_pdf/")
        if archive.testzip() is not None:
            raise RuntimeError("Built ZIP failed its CRC check")
    print(f"Plugin ZIP files: {len(files)}")
    for source in files:
        print("  pymol_vector_pdf/" + source.relative_to(SRC).as_posix())
    return zip_path


def build_python_distributions(out_dir: Path) -> None:
    cmd = [sys.executable, "-m", "build", "--outdir", str(out_dir)]
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def write_checksums(out_dir: Path, version: str) -> Path:
    files = sorted(
        [
            path
            for path in out_dir.iterdir()
            if path.is_file()
            and path.name != "SHA256SUMS.txt"
            and path.name.startswith(f"pymol_vector_pdf-{version}")
        ]
    )
    lines = [f"{sha256(path)}  {path.name}" for path in files]
    checksum_path = out_dir / "SHA256SUMS.txt"
    checksum_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return checksum_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "release"), help="Output directory")
    parser.add_argument(
        "--dist",
        action="store_true",
        help="Also build the Python wheel and source distribution",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.out).resolve()
    version = read_version()
    zip_path = build_plugin_zip(version, out_dir)
    print(f"Plugin ZIP : {zip_path} ({zip_path.stat().st_size / 1024:.1f} KiB)")

    if args.dist:
        build_python_distributions(out_dir)

    checksum_path = write_checksums(out_dir, version)
    print(f"Checksums  : {checksum_path}")
    for line in checksum_path.read_text(encoding="utf-8").splitlines():
        print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
