@echo off
call "%~dp0integration\run.cmd" desktop %*
exit /b %ERRORLEVEL%
