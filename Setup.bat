@echo off
title Yeek.bg setup
cd /d "%~dp0"

py -3.15 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.15 is needed. Get it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)

echo [1 of 3] Making a private Python in the .venv folder...
".venv\Scripts\python.exe" -m pip --version >nul 2>nul
if not "%errorlevel%"=="0" py -3.15 -m venv --clear .venv
if not "%errorlevel%"=="0" goto failed

rem Keep downloads in this folder, so a stopped setup can carry on and nothing is left elsewhere.
set "PIP_CACHE_DIR=%cd%\.cache\pip"
echo [2 of 3] Installing the libraries. The first time, this downloads about 2 GB...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if not "%errorlevel%"=="0" goto failed

echo [3 of 3] Downloading the AI models, about 1.5 GB...
".venv\Scripts\python.exe" get_models.py
if not "%errorlevel%"=="0" goto failed

".venv\Scripts\python.exe" -c "import torch, torchvision"
if not "%errorlevel%"=="0" (
  echo.
  echo The libraries can't start. This PC may need the Microsoft Visual C++ Redistributable:
  echo https://aka.ms/vs/17/release/vc_redist.x64.exe
  goto failed
)
if exist ".cache\pip" rmdir /s /q ".cache\pip"

echo.
echo All set. Double-click Yeek.bg.bat to start.
pause
exit /b 0

:failed
echo.
echo Setup didn't finish. The message above says why. You can run Setup.bat again to continue.
pause
exit /b 1
