@echo off
setlocal
python -m models.forecast_v06.report %*
if errorlevel 1 (
    echo.
    echo Forecast v0.6 failed. Check the error message above.
    exit /b 1
)
echo.
echo Forecast v0.6 completed.
endlocal
