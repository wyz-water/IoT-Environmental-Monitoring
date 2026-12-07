@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m scripts.build_release_v10
) else (
    python -m scripts.build_release_v10
)
if errorlevel 1 pause
