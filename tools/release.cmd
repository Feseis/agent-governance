@echo off
chcp 65001 >nul
rem Run from a human terminal (double-click), not from an agent session.
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo [release] apply tools\*.patch, run checks, rebuild product, update hosts...
py -3 tools\release.py
echo.
pause
