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
  echo 找不到安装包所在目标目录：%TARGET%
  pause
  exit /b 1
)
py -3 "%PKG%\scripts\install.py" --target "%TARGET%" --only hook,docs --force --host none
if errorlevel 1 goto fail
py -3 "%PKG%\scripts\install.py" --target "%TARGET%" --host trae,codex,workbuddy
if errorlevel 1 goto fail
popd >nul 2>&1
echo.
echo 安装完成：已写入 .agov/ 并更新宿主接线；请重启宿主或开新会话。
pause
exit /b 0
:fail
popd >nul 2>&1
echo.
echo 安装失败，请查看上方输出。
pause
exit /b 1
