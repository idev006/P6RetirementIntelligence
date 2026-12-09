@echo off
rem Double-click: collect today's unanswered questions, write the report and prepare the drafters' batches.
rem Report: data\daily\<date>\REPORT.md   Batches: data\ai_drafts\daily-<date>\
chcp 65001 >nul
set PYTHONPATH=%~dp0src
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 scripts\daily_gaps.py --days 1 --limit 40
pause
