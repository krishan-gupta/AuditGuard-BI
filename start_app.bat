@echo off
title Autonomous BI Guardrail Launcher
cd /d "%~dp0"

echo ===================================================
echo   Autonomous BI Guardrail - One-Click Launcher
echo ===================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment (.venv) not found!
    echo Please run: python -m venv .venv ^&^& .\.venv\Scripts\pip install -r backend\requirements.txt
    pause
    exit /b 1
)

if not exist "benchmarks\datasets\uci_online_retail_10k.csv" (
    echo [1/3] Generating benchmark & demo datasets...
    ".venv\Scripts\python.exe" benchmarks\generate_datasets.py
) else (
    echo [1/3] Demo datasets ready.
)

echo [2/3] Starting FastAPI Backend on http://localhost:8000 ...
start "BI Guardrail Backend (Port 8000)" cmd /k "cd /d "%~dp0" && ".venv\Scripts\python.exe" -m uvicorn backend.main:app --reload --port 8000"

echo [3/3] Starting React Frontend on http://localhost:5173 ...
start "BI Guardrail Frontend (Port 5173)" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo Waiting for servers to initialize...
timeout /t 4 /nobreak >nul

echo Opening http://localhost:5173 in your browser...
start "" "http://localhost:5173"

echo.
echo Both servers are running in separate windows. Close those windows to stop the app.
timeout /t 3 /nobreak >nul
