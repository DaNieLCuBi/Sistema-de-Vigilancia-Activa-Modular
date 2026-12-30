@echo off
setlocal
if /I "%~1"=="demo" set "VIGIA_DEMO_CAMERAS=USB 2"
cd /d "%~dp0"
"backend\.venv\Scripts\python.exe" backend\scripts\launch.py
if errorlevel 1 pause
