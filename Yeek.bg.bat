@echo off
title Yeek.bg
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Yeek.bg isn't set up on this PC yet. Run Setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py
if not "%errorlevel%"=="0" pause
