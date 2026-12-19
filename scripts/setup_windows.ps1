#requires -Version 5.1
<#
.SYNOPSIS
    Create a ready-to-use PyMOL environment on Windows and install the Vector
    PDF Exporter plugin.

.DESCRIPTION
    Creates a virtual environment, installs open-source PyMOL from PyPI, installs
    vtracer and this plugin, then copies the plugin into PyMOL's startup folder.
    Run it from the repository root:

        powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1

    For development extras (pytest, Pillow, PyMuPDF, build):

        powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1 -Dev

.PARAMETER Python
    Python launcher used to create the virtual environment (default: python).
    Python 3.11 or 3.12 (64-bit) is recommended because PyMOL wheels exist for them.

.PARAMETER VenvDir
    Virtual environment directory (default: <repo>\.venv).

.PARAMETER Dev
    Also install development/test dependencies.

.EXAMPLE
    .\scripts\setup_windows.ps1 -Dev
#>
[CmdletBinding()]
param(
    [string]$Python = "python",
    [string]$VenvDir = "",
    [switch]$Dev
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $VenvDir) { $VenvDir = Join-Path $Root ".venv" }
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"

Write-Host "== PyMOL Vector PDF Exporter setup =="
Write-Host "Repository : $Root"
Write-Host "Venv       : $VenvDir"

if (-not (Test-Path -LiteralPath $VenvPy)) {
    Write-Host "[1/4] Creating virtual environment..."
    & $Python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to create the virtual environment with '$Python'." }
} else {
    Write-Host "[1/4] Reusing existing virtual environment."
}

Write-Host "[2/4] Upgrading pip and installing PyMOL + Qt GUI + vtracer from PyPI..."
& $VenvPy -m pip install --upgrade pip setuptools wheel
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $VenvPy -m pip install "pymol-open-source>=3.0.0" "PyQt5>=5.15" "vtracer>=1.0.0"
if ($LASTEXITCODE -ne 0) { throw "Failed to install PyMOL/PyQt5/vtracer. Python 3.11 or 3.12 (64-bit) is recommended." }

if ($Dev) {
    Write-Host "[3/4] Installing the plugin in editable mode with dev extras..."
    & $VenvPy -m pip install -e "$Root[dev,pymol,gui]"
} else {
    Write-Host "[3/4] Installing the plugin package (editable, no extra dependencies)..."
    & $VenvPy -m pip install -e $Root --no-deps
}
if ($LASTEXITCODE -ne 0) { throw "Failed to install pymol-vector-pdf." }

Write-Host "[4/4] Copying the plugin into PyMOL's startup directory..."
& $VenvPy (Join-Path $PSScriptRoot "install_plugin.py")
if ($LASTEXITCODE -ne 0) { throw "Failed to install the PyMOL plugin." }

Write-Host ""
Write-Host "Done. Start PyMOL with:"
Write-Host "    $(Join-Path $PSScriptRoot 'start_pymol.bat')"
Write-Host "Then use: File -> Export Image As -> PDF..."
Write-Host "or run the command: pdf figure.pdf  (vector_pdf is a compatible alias)"
if ($Dev) {
    Write-Host "Run tests with:"
    Write-Host "    $VenvPy -m pytest -q"
}
