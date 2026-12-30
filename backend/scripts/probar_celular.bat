@echo off
cd /d "%~dp0..\.."
"backend\.venv\Scripts\python.exe" -B backend\scripts\probar_celular.py
pause
