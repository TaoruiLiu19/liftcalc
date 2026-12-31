@echo off
call "%~dp0integration\run.cmd" rollback %*
exit /b %ERRORLEVEL%
