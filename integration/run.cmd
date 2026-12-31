@echo off
setlocal
pushd "%~dp0.." || exit /b 1
set "PY=%LIFTCALC_DEV_PY%"
if defined PY goto execute
for %%P in (".venv\Scripts\python.exe" "..\liftcalc\.venv\Scripts\python.exe") do (
  if exist "%%~fP" (
    "%%~fP" -c "import pytest, packaging.requirements" >nul 2>&1
    if not errorlevel 1 (
      set "PY=%%~fP"
      goto execute
    )
  )
)
set "PY=python"
:execute
"%PY%" -B -X utf8 integration\module.py %*
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" echo LiftCalc failed with code %RC%.
exit /b %RC%
