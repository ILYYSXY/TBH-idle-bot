@echo off
chcp 936 >nul
cd /d "%~dp0"
set PY=python
where %PY% >nul 2>&1
if errorlevel 1 (
  echo [ERROR] 未找到 Python, 请先安装 Python 3.8+ 64位 并勾选 Add Python to PATH
  echo 若提示缺依赖, 执行: python -m pip install -r requirements.txt
  echo 或用配套的绿色版(解压即用, 无需安装 Python)。
  pause
  exit /b 1
)

echo ============================================
echo   TBH 挂机脚本
echo ============================================
echo.
echo   [1] 启动挂机主程序  (日志窗口)
echo   [2] 采集模板工具  (框选宝箱/魔方等)
echo   [3] 环境自检
echo   [4] 退出
echo.
set /p choice=请选择 (1/2/3/4):

if "%choice%"=="1" goto main
if "%choice%"=="2" goto capture
if "%choice%"=="3" goto check
if "%choice%"=="4" goto end
goto main

:main
%PY% main.py
goto end

:capture
%PY% capture_tool.py
goto end

:check
%PY% main.py --check
pause
goto end

:end
echo.
echo 程序已结束。
pause
