@echo off
setlocal
rem Rebuild the portable folder. Override with LIFTCALC_BASE_PY if Python 3.12 lives elsewhere.
set "PY=%LIFTCALC_BASE_PY%"
if "%PY%"=="" set "PY=E:\python\Python312\python.exe"
if not exist "%PY%" (
  echo [ERROR] Python not found: %PY%
  echo Set LIFTCALC_BASE_PY to your Python 3.12 executable, then run again.
  exit /b 1
)
"%PY%" "%~dp0build.py" %*
exit /b %ERRORLEVEL%
