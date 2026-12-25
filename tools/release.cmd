@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo [release] 应用 tools\*.patch、校验、重建产物、更新宿主并同步下游；请勿在 agent 会话内运行。
py -3 tools\release.py --apply-target
echo.
pause
