@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "PYTHONPATH=backend"
if not exist TEST_REPORTS mkdir TEST_REPORTS

echo [1/6] NEOTRIX: generating deterministic synthetic fixtures...
.venv\Scripts\python.exe scripts\generate_test_data.py
if errorlevel 1 exit /b 1

echo [2/6] Running backend acceptance tests...
.venv\Scripts\python.exe -m pytest -q --junitxml=TEST_REPORTS\pytest-results.xml
set "PYTEST_STATUS=%errorlevel%"

echo [3/6] Checking Python style...
.venv\Scripts\ruff.exe check backend tests scripts
set "RUFF_STATUS=%errorlevel%"

echo [4/6] Measuring ingestion fixtures...
.venv\Scripts\python.exe scripts\benchmark_ingestion.py
set "BENCH_STATUS=%errorlevel%"

echo [5/6] Building frontend...
pushd frontend
call npm run build
set "BUILD_STATUS=%errorlevel%"
popd

echo [6/6] Running browser acceptance tests when local services are available...
curl --silent --fail http://127.0.0.1:8000/api/health >nul 2>nul
set "API_STATUS=%errorlevel%"
curl --silent --fail http://127.0.0.1:5173/ >nul 2>nul
set "UI_STATUS=%errorlevel%"
set "E2E_STATUS=2"
if "%API_STATUS%"=="0" if "%UI_STATUS%"=="0" (
  pushd frontend
  call npm run test:e2e -- --reporter=junit > ..\TEST_REPORTS\playwright-results.xml
  set "E2E_STATUS=!errorlevel!"
  popd
)

.venv\Scripts\python.exe scripts\compile_verification_reports.py TEST_REPORTS\pytest-results.xml TEST_REPORTS\playwright-results.xml
set "REPORT_STATUS=%errorlevel%"
echo Backend=%PYTEST_STATUS% Ruff=%RUFF_STATUS% Benchmarks=%BENCH_STATUS% Frontend=%BUILD_STATUS% Browser=%E2E_STATUS% Reports=%REPORT_STATUS%
if not "%PYTEST_STATUS%"=="0" exit /b 1
if not "%RUFF_STATUS%"=="0" exit /b 1
if not "%BENCH_STATUS%"=="0" exit /b 1
if not "%BUILD_STATUS%"=="0" exit /b 1
if not "%REPORT_STATUS%"=="0" exit /b 1
exit /b 0
