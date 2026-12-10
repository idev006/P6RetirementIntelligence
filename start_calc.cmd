@echo off
rem Double-click: open the calculator to the team's phones and show the link. start_calc.cmd -Stop closes it.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_calc.ps1" %*
pause
