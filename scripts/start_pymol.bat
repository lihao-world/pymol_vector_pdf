@echo off
setlocal
set "ROOT=%~dp0.."
if not exist "%ROOT%\.venv\Scripts\pymol.exe" (
  echo [Vector PDF Exporter] PyMOL environment not found at "%ROOT%\.venv".
  echo Run this once first:
  echo   powershell -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
  pause
  exit /b 1
)
cd /d "%ROOT%"
"%ROOT%\.venv\Scripts\pymol.exe" %*
