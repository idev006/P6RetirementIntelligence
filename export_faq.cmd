@echo off
rem Double-click: write the review sheet and open its folder.
chcp 65001 >nul
set PYTHONPATH=%~dp0src
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0scripts\expert_sheet.py" export %*
if not errorlevel 1 start "" "%~dp0data\expert"
echo.
pause
