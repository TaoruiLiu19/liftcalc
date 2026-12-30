@echo off
call "%~dp0integration\run.cmd" build %*
exit /b %ERRORLEVEL%
