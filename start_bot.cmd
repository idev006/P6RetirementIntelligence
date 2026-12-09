@echo off
rem Double-click to start or restart the LINE test bot.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_bot.ps1" %*
echo.
pause
