@echo off
rem Double-click (newest sheet) or drop a CSV on this file. Restarts the bot when something changed.
chcp 65001 >nul
set PYTHONPATH=%~dp0src
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0scripts\expert_sheet.py" import %*
if not errorlevel 1 powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_bot.ps1"
echo.
pause
