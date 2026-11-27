@echo off
REM Double-click this file to install the PDF Row Classifier on a new computer.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
pause
