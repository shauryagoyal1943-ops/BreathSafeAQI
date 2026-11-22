@echo off
setlocal
cd /d "%~dp0"

set "PYTHON=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not exist "%PYTHON%" (
  echo Python 3.11 was not found at:
  echo %PYTHON%
  echo Install Python 3.11 or edit this launcher to point to python.exe.
  pause
  exit /b 1
)

start "BreathSee API" "%PYTHON%" -m breathsee_aqi.api
start "BreathSee CPCB sync" "%PYTHON%" -m breathsee_aqi.sync_datagov --watch --interval-seconds 3600
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:8000"

