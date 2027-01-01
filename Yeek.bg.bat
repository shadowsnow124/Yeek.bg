@echo off
title Yeek.bg
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Yeek.bg isn't set up on this PC yet. Run Setup.bat first.
  pause
  exit /b 1
)
if not exist "check.py" (
  echo check.py is missing. Download Yeek.bg again from https://github.com/shadowsnow124/Yeek.bg
  pause
  exit /b 1
)
".venv\Scripts\python.exe" check.py
if not "%errorlevel%"=="0" pause
