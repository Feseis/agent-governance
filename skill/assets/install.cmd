@echo off
chcp 65001 >nul
setlocal
set "PKG=%~dp0"
set "PKG=%PKG:~0,-1%"
for %%I in ("%PKG%\..") do set "TARGET=%%~fI"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
pushd "%TARGET%" >nul 2>&1
if errorlevel 1 (
  echo Target directory not found: %TARGET%
  pause
  exit /b 1
)
py -3 "%PKG%\scripts\install.py" --target "%TARGET%" --only hook,docs --force --host none
if errorlevel 1 goto fail
py -3 "%PKG%\scripts\install.py" --target "%TARGET%" --host trae,codex,workbuddy
if errorlevel 1 goto fail
popd >nul 2>&1
echo.
echo Done: installed to .agov and updated host hooks. Restart hosts or start a new session.
pause
exit /b 0
:fail
popd >nul 2>&1
echo.
echo Install failed. See output above.
pause
exit /b 1
