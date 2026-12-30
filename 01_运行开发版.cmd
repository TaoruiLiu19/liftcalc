@echo off
call "%~dp0integration\run.cmd" run %*
exit /b %ERRORLEVEL%
