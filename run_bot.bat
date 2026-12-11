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
"%PY%" main.py
if errorlevel 1 (
  echo.
  echo 运行出错，请看上方提示。若提示缺依赖，先执行: python -m pip install -r requirements.txt
  pause
)
