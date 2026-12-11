@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where %PY% >nul 2>&1
if errorlevel 1 (
  echo [ERROR] 未找到 Python，请先安装 Python 3.8+ 64位 并勾选 Add Python to PATH
  echo 或用配套的绿色版（解压即用，无需安装 Python）。
  pause
  exit /b 1
)
"%PY%" capture_tool.py
echo.
echo 采集工具已结束，按任意键关闭。
pause >nul
