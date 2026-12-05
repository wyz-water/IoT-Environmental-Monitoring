@echo off
setlocal
cd /d "%~dp0"
python -m models.forecast_v05.report %*
if errorlevel 1 (
    echo.
    echo Diagnostics failed. Please read the error message above.
    pause
    exit /b 1
)
echo.
echo Diagnostics completed.
pause
