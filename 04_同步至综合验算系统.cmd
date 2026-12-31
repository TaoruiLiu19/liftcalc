@echo off
call "%~dp0integration\run.cmd" sync %*
exit /b %ERRORLEVEL%
