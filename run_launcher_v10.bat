@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m release_v10.entry
) else (
    python -m release_v10.entry
)
if errorlevel 1 pause
