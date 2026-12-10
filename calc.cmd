@echo off
rem Double-click: open the benefit calculator in the browser. Close this window to stop it.
chcp 65001 >nul
set PYTHONPATH=%~dp0src
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" -X utf8 -u -m p6ri.composition --calc %*
if errorlevel 1 pause
