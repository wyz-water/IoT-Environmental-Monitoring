@echo off
setlocal
title IoT Environmental Monitoring - Dependency Setup
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1" %*
set "IOT_INSTALL_EXIT=%ERRORLEVEL%"
if not defined IOT_INSTALL_NO_PAUSE pause
exit /b %IOT_INSTALL_EXIT%
