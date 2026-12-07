@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m analysis.gui
) else (
    python -m analysis.gui
)
if errorlevel 1 pause
