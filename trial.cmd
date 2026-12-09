@echo off
rem Double-click: run the FAQ screen on the practice copy (port 8766) for the usability trial.
rem First time (or to start over): .venv\Scripts\python.exe scripts\trial.py prepare
chcp 65001 >nul
set PYTHONPATH=%~dp0src
if not exist "%~dp0data\trial\knowledge.db" (
  echo ยังไม่ได้เตรียมสภาพแวดล้อมทดลอง ให้รัน: .venv\Scripts\python.exe scripts\trial.py prepare
  pause
  exit /b 1
)
cd /d "%~dp0data\trial"
"%~dp0.venv\Scripts\python.exe" -X utf8 -m p6ri.composition --studio knowledge.db
if errorlevel 1 pause
