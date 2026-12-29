@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=backend
start "NEOTRIX API" cmd /k ".venv\Scripts\python.exe -m uvicorn neotrix.api:app --host 127.0.0.1 --port 8000"
cd frontend
start "NEOTRIX UI" cmd /k "npm run dev"
