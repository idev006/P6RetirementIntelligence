@echo off
rem Double-click: collect the documents listed in docs\knowledge\document_sources.csv into a new folder.
rem To check files saved by hand from a browser:  collect_documents.cmd ingest C:\path\to\folder
chcp 65001 >nul
set PYTHONPATH=%~dp0src
if "%~1"=="" (set MODE=fetch) else (set MODE=%*)
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0scripts\collect_documents.py" %MODE%
echo.
pause
