@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=backend
start "AION API" cmd /k ".venv\Scripts\python.exe -m uvicorn aion.api:app --host 127.0.0.1 --port 8000"
cd frontend
start "AION UI" cmd /k "npm run dev"
