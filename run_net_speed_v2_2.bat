@echo off
setlocal
cd /d "%~dp0"
title Network Speed Widget

echo ============================================
echo   Network Speed Widget
echo ============================================
echo.

REM Use a project-local environment so VS Code's other Python installs
REM and package versions cannot conflict with this widget.
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [1/3] Creating Python 3.14 virtual environment...
    py -3.14 -m venv "%~dp0.venv"
    if errorlevel 1 (
        echo Python 3.14 launcher was not found. Trying the default Python 3...
        py -3 -m venv "%~dp0.venv"
        if errorlevel 1 goto :error
    )
)

set "PYTHON=%~dp0.venv\Scripts\python.exe"

REM A working local installation starts without contacting the package index.
"%PYTHON%" -c "import psutil, PySide6; from PySide6 import QtCore, QtGui, QtSvg, QtWidgets; assert psutil.version_info[:2] >= (5,9) and PySide6.__version_info__[:2] >= (6,6)" 2>nul
if errorlevel 1 (
    echo [2/3] Installing required packages...
    "%PYTHON%" -m pip install -r "%~dp0requirements_net_speed_v2_2.txt"
    if errorlevel 1 goto :error
)

if /i "%~1"=="--check" (
    "%PYTHON%" "%~dp0net_speed_v2_2.py" --check
    if errorlevel 1 exit /b 1
    echo Widget check passed.
    exit /b 0
)

echo.
echo [3/3] Starting widget...
"%PYTHON%" "%~dp0net_speed_v2_2.py"
if errorlevel 1 goto :error
goto :end

:error
echo.
echo Startup failed. Check Python 3 and the project files listed in the README.
if /i "%~1"=="--check" exit /b 1
pause

:end
endlocal
