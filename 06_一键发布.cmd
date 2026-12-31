@echo off
call "%~dp0integration\run.cmd" publish %*
exit /b %ERRORLEVEL%
