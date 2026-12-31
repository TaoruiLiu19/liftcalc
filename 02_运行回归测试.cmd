@echo off
call "%~dp0integration\run.cmd" test %*
exit /b %ERRORLEVEL%
