@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m analysis.gui_v073
) else (
    python -m analysis.gui_v073
)
if errorlevel 1 pause
