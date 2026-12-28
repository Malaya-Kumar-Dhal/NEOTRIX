@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=backend
.venv\Scripts\python.exe -m pytest -q
if errorlevel 1 exit /b 1
.venv\Scripts\ruff.exe check backend tests
if errorlevel 1 exit /b 1
cd frontend
call npm run build
if errorlevel 1 exit /b 1
if /I "%~1"=="--e2e" call npm run test:e2e
exit /b %errorlevel%
